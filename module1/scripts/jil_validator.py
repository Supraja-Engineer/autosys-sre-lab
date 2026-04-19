import re
import argparse

KNOWN_MACHINES = {
    "cg-prod-batch01", "cg-prod-batch02", "cg-prod-batch03",
    "cg-prod-recon01", "cg-prod-rpt01", "cg-prod-rpt02",
    "cg-prod-mkt01", "cg-prod-trade01"
}

REQUIRED_ATTRS = {
    "CMD": ["job_type", "machine", "owner", "command"],
    "BOX": ["job_type", "owner"],
    "FT":  ["job_type", "owner", "watch_file"],
    "FW":  ["job_type", "owner", "watch_file"],
}

def parse_jil(filepath):
    jobs = []
    current_job = None

    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            if line.startswith("insert_job:"):
                if current_job:
                    jobs.append(current_job)
                job_name = line.split(":", 1)[1].strip()
                current_job = {"name": job_name, "attrs": {}}

            elif ":" in line and current_job:
                key, _, value = line.partition(":")
                current_job["attrs"][key.strip()] = value.strip()

    if current_job:
        jobs.append(current_job)

    return jobs

def validate_job(job, all_job_names):
    results = []
    name     = job["name"]
    attrs    = job["attrs"]
    job_type = attrs.get("job_type", "").upper()

    required = REQUIRED_ATTRS.get(job_type, [])
    for attr in required:
        if attr not in attrs:
            results.append(("ERROR", name, f"Missing required attribute: '{attr}'"))

    if job_type == "CMD":
        machine = attrs.get("machine", "")
        if machine and machine not in KNOWN_MACHINES:
            results.append(("ERROR", name, f"Machine '{machine}' not in known inventory"))

    for log_attr in ["std_out_file", "std_err_file"]:
        log_path = attrs.get(log_attr, "")
        if log_path and "$DATE" not in log_path:
            results.append(("WARNING", name, f"'{log_attr}' missing $DATE — logs overwritten daily"))

    if job_type == "CMD" and "max_run_alarm" not in attrs:
        results.append(("WARNING", name, "No max_run_alarm — long running jobs won't alert"))

    if job_type == "CMD" and "alarm_if_fail" not in attrs:
        results.append(("WARNING", name, "No alarm_if_fail — failures may go unnoticed"))

    condition = attrs.get("condition", "")
    if condition:
        referenced = re.findall(r's\(([^)]+)\)', condition)
        for ref in referenced:
            if ref not in all_job_names:
                results.append(("ERROR", name, f"Condition references unknown job: '{ref}'"))

    if not attrs.get("owner"):
        results.append(("ERROR", name, "No owner set"))

    if not attrs.get("description"):
        results.append(("INFO", name, "No description — recommended for documentation"))

    return results

def validate_file(filepath, verbose=False):
    print(f"\n{'='*60}")
    print(f"  JIL Validator — Capital Group Autosys SRE Lab")
    print(f"  File: {filepath}")
    print(f"{'='*60}\n")

    jobs         = parse_jil(filepath)
    all_job_names = {j["name"] for j in jobs}

    print(f"  Found {len(jobs)} job(s): {', '.join(all_job_names)}\n")

    all_results = []
    for job in jobs:
        results = validate_job(job, all_job_names)
        all_results.extend(results)

        if verbose or results:
            print(f"  Job: {job['name']}  [{job['attrs'].get('job_type','?')}]")
            if not results:
                print(f"    [OK] No issues found")
            for severity, _, message in results:
                icon = {"ERROR":"FAIL","WARNING":"WARN","INFO":"INFO"}[severity]
                print(f"    [{icon}] {message}")
            print()

    errors   = [r for r in all_results if r[0] == "ERROR"]
    warnings = [r for r in all_results if r[0] == "WARNING"]
    infos    = [r for r in all_results if r[0] == "INFO"]

    print(f"{'─'*60}")
    print(f"  SUMMARY")
    print(f"  Jobs validated : {len(jobs)}")
    print(f"  Errors         : {len(errors)}")
    print(f"  Warnings       : {len(warnings)}")
    print(f"  Info           : {len(infos)}")
    print(f"{'─'*60}")

    if errors:
        print(f"\n  FAILED — fix errors before loading to production\n")
    elif warnings:
        print(f"\n  PASSED with warnings — review before loading\n")
    else:
        print(f"\n  PASSED — JIL file is valid\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autosys JIL Validator")
    parser.add_argument("--file",    required=True, help="Path to .jil file")
    parser.add_argument("--verbose", action="store_true", help="Show all jobs")
    args = parser.parse_args()
    validate_file(args.file, args.verbose)