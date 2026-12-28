import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
from pathlib import Path
import time

try:
    from .jev_classify_map import LifetimeBudgetReached, budgeted_runtime, canonical
    from .jev_course_classification import state_fingerprint
    from .jev_discovery_facets import DISCOVERY_FACETS_VERSION, RUBRIC_FINGERPRINT, _bindings, facet_record, facet_request, revalidate_facets
    from .processing_jobs import connect
    from .provider_runtime import ProviderDeferred
except ImportError:
    from jev_classify_map import LifetimeBudgetReached, budgeted_runtime, canonical
    from jev_course_classification import state_fingerprint
    from jev_discovery_facets import DISCOVERY_FACETS_VERSION, RUBRIC_FINGERPRINT, _bindings, facet_record, facet_request, revalidate_facets
    from processing_jobs import connect
    from provider_runtime import ProviderDeferred


def input_fingerprint(course, taxonomy):
    return state_fingerprint({"bindings": _bindings(course, course["readings"], taxonomy), "course": course})


def classify_course(runtime, course, taxonomy, model):
    request = facet_request(course, course["readings"], taxonomy)
    payload = {"model": model, **request}
    while True:
        try:
            response = runtime.request("typesafe", model, "systemone", payload,
                                       estimated_tokens=max(1, math.ceil(len(canonical(payload).encode()) / 3)),
                                       job_id=input_fingerprint(course, taxonomy), cache_version=DISCOVERY_FACETS_VERSION)
            break
        except ProviderDeferred as error:
            delay = error.next_attempt_at - time.time()
            if any(word in str(error).lower() for word in ("daily", "cost", "lifetime")) or delay > 60:
                raise
            time.sleep(max(.1, delay))
    return {"course_key": course["course_key"], "readings": course["readings"],
            "decision": facet_record(course, course["readings"], taxonomy, response)}


def validate_input(courses):
    if not isinstance(courses, list):
        raise ValueError("Facet inputs require a course list")
    keys = set()
    for course in courses:
        if not isinstance(course, dict) or not isinstance(course.get("course_key"), str) or not course["course_key"]:
            raise ValueError("Facet inputs require nonempty source course keys")
        if course["course_key"] in keys:
            raise ValueError("Facet inputs require unique source course keys")
        keys.add(course["course_key"])
        if not isinstance(course.get("readings"), list):
            raise ValueError("Every facet course requires an explicit readings list")
        if any(not isinstance(reading, dict) or reading.get("course_key") != course["course_key"] for reading in course["readings"]):
            raise ValueError("Reading metadata must bind to the same source course key")


def validate_wrapper(record, course, taxonomy):
    if record.get("course_key") != course["course_key"] or record.get("readings") != course["readings"]:
        raise ValueError("Facet wrapper identity or original reading metadata changed")
    revalidate_facets(record.get("decision", {}), course, course["readings"], taxonomy)
    return record


def run(input_path, taxonomy_path, database_path, profile, workers=2, model="jev-1.13.0", batch_limit=None):
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 16:
        raise ValueError("Use one to sixteen coordinated workers")
    if batch_limit is not None and (isinstance(batch_limit, bool) or not isinstance(batch_limit, int) or batch_limit < 0):
        raise ValueError("batch_limit must be a nonnegative course-request limit")
    source = json.loads(Path(input_path).read_text())
    courses = source.get("courses") if isinstance(source, dict) else source
    validate_input(courses)
    taxonomy = json.loads(Path(taxonomy_path).read_text())
    taxonomy_hash = state_fingerprint(taxonomy)
    current = {course["course_key"]: (course, input_fingerprint(course, taxonomy)) for course in courses}
    with connect(database_path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS jev_facet_results (course_key TEXT NOT NULL,input_hash TEXT NOT NULL,taxonomy_hash TEXT NOT NULL,model TEXT NOT NULL,version TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(course_key,input_hash,taxonomy_hash,model,version))")
        saved = {(row["course_key"], row["input_hash"]): json.loads(row["result"]) for row in connection.execute(
            "SELECT course_key,input_hash,result FROM jev_facet_results WHERE taxonomy_hash=? AND model=? AND version=?",
            (taxonomy_hash, model, DISCOVERY_FACETS_VERSION))}
    results = {}
    for key, (course, fingerprint) in current.items():
        if (key, fingerprint) in saved:
            results[key] = validate_wrapper(saved[(key, fingerprint)], course, taxonomy)
    pending = [course for course in courses if course["course_key"] not in results]
    if batch_limit is not None:
        pending = pending[:batch_limit]
    runtime = budgeted_runtime(str(database_path), profile)
    deferred, failed = set(), set()
    budget_stopped = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {}
        iterator = iter(pending)
        exhausted = False
        while True:
            while len(futures) < workers and not exhausted and not budget_stopped:
                course = next(iterator, None)
                if course is None:
                    exhausted = True
                    break
                futures[pool.submit(classify_course, runtime, course, taxonomy, model)] = course
            if not futures:
                break
            future = next(as_completed(futures))
            course = futures.pop(future)
            key = course["course_key"]
            try:
                record = validate_wrapper(future.result(), course, taxonomy)
            except LifetimeBudgetReached:
                budget_stopped = True
                deferred.add(key)
                continue
            except ProviderDeferred as error:
                deferred.add(key)
                if any(word in str(error).lower() for word in ("daily", "cost", "lifetime")):
                    budget_stopped = True
                continue
            except Exception as error:
                failed.add(key)
                print(canonical({"facet_failure": type(error).__name__, "affected": 1}), flush=True)
                continue
            with connect(database_path) as connection:
                connection.execute("INSERT OR REPLACE INTO jev_facet_results VALUES (?,?,?,?,?,?)",
                                   (key, current[key][1], taxonomy_hash, model, DISCOVERY_FACETS_VERSION, canonical(record)))
            results[key] = record
            if len(results) % 20 == 0:
                print(canonical({"saved_results": len(results), "source_identities": len(courses), "usage": runtime.usage()}), flush=True)
    records = [results[course["course_key"]] for course in courses if course["course_key"] in results]
    valid = sum(all(decision["status"] != "invalid-answer" for decision in record["decision"]["facet_decisions"]) for record in records)
    summary = {"source_identities": len(courses), "saved_results": len(records), "valid_answers": valid,
               "invalid_answers": len(records) - valid, "remaining": len(courses) - len(records),
               "not_validly_classified": len(courses) - valid,
               "courses_with_supported_facets": sum(bool(record["decision"]["accepted_facets"]) for record in records),
               "deferred_keys": len(deferred), "failed_keys": len(failed), "budget_stopped": budget_stopped,
               "usage": runtime.usage()}
    runtime.close()
    print(canonical(summary), flush=True)
    return {"format": "topclass-jev-discovery-facets-v4", "question_version": DISCOVERY_FACETS_VERSION,
            "rubric_fingerprint": RUBRIC_FINGERPRINT, "taxonomy_fingerprint": taxonomy_hash,
            "records": records, "summary": summary}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Resolve source-bound discovery facets with resumable, lifetime-budgeted Jev requests")
    for name in ("input", "taxonomy", "database", "profile", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--model", default="jev-1.13.0")
    parser.add_argument("--batch-limit", type=int)
    parser.add_argument("--allow-model-calls", action="store_true")
    args = parser.parse_args(argv)
    if not args.allow_model_calls:
        parser.error("Explicit provider-processing authorization is required")
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError("Use a fresh output path")
    profile = json.loads(args.profile.read_text())
    result = run(args.input, args.taxonomy, args.database, profile, args.workers, args.model, args.batch_limit)
    with args.out.open("x", encoding="utf-8") as destination:
        json.dump(result, destination, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
