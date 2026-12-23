"""Bounded command interface for people and coding agents."""
from contextvars import ContextVar
from pathlib import Path
import argparse
import json
from .records import verify_run
import sys
import traceback
import shutil
import uuid
from .config import load_config
from .utils import PROJECT,RESULTS,new_run,runtime_lock,write_json,sha256,now,note,finalize

_RESULT = ContextVar('command_result', default=None)
_ERROR = ContextVar('command_error', default=None)


def _publish(value, indent=None):
    sink = _RESULT.get()
    if sink is None:
        print(json.dumps(value, ensure_ascii=False, indent=indent))
    else:
        sink.append(value)

def resolve_project_file(value):
    p=Path(value)
    return p.resolve() if p.is_absolute() else (PROJECT/p).resolve()

def _run(argv=None):
    parser=argparse.ArgumentParser(description="Typhoon Virtual HIL teaching workflow")
    sub=parser.add_subparsers(dest="command",required=True)
    from .knowledge_cli import register
    register(sub)
    for name in ["doctor","smoke","prepare-models"]: sub.add_parser(name)
    p=sub.add_parser('pmsm-benchmark')
    p.add_argument('--action', required=True, choices=[
        'score', 'replay-search', 'replay-diagnosis', 'search', 'diagnose',
        'build-registry', 'validate-registry', 'freeze', 'verify-freeze',
        'scenarios', 'calibrate'])
    p.add_argument('--input', required=True)
    p.add_argument('--window-ms', type=int)
    p.add_argument('--expected-sha256')
    p=sub.add_parser('pmsm-measured')
    p.add_argument('--action',choices=['prepare','query','verify'],required=True)
    p.add_argument('--output-dir',required=True)
    p.add_argument('--input-dir');p.add_argument('--case-id');p.add_argument('--query-file')
    p=sub.add_parser('pmsm-research')
    p.add_argument('--action',choices=['index','search','verify'],required=True)
    p.add_argument('--output-dir',required=True)
    p.add_argument('--problem',default='configs/pmsm_search_pilot.json')
    p.add_argument('--strategy',choices=['llm','random'],default='llm')
    p.add_argument('--service',default='configs/ai_service_research.json')
    p=sub.add_parser('pmsm-diagnosis')
    p.add_argument('--action', choices=[
        'prepare', 'run', 'feedback-check', 'review', 'verify',
        'freeze-measured-comparison', 'compare-measured', 'qualify-measured-evidence', 'screen-pmsg-voltage',
    ], required=True)
    p.add_argument('--output-dir',required=True)
    p.add_argument('--normal-source');p.add_argument('--anomaly-source')
    p.add_argument('--dataset-dir');p.add_argument('--case-id')
    p.add_argument('--query-budget',type=int,default=3)
    p.add_argument('--search-dir');p.add_argument('--service',default='configs/ai_service_research.json')
    p.add_argument('--source-session')
    from .adapters import supported_models
    p=sub.add_parser("inspect");p.add_argument("--model",choices=supported_models(),default="rlc_filter")
    sub.add_parser("list-cases")
    p=sub.add_parser("validate-case");p.add_argument("--case",required=True)
    p=sub.add_parser("run-case");p.add_argument("--case",required=True)
    p=sub.add_parser("practice-model");p.add_argument("--model-file",required=True)
    p=sub.add_parser("check-tle9877");p.add_argument("--profile",default="configs/tle9877_sample.json")
    p.add_argument("--current-a",type=float)
    p=sub.add_parser("lin-encode");p.add_argument("--rpm",type=float,required=True)
    p.add_argument("--post-set",type=int,default=0)
    p.add_argument("--profile",default="configs/tle9877_sample.json")
    p=sub.add_parser("lin-decode");p.add_argument("--frame",choices=["control","status","version"],required=True)
    p.add_argument("--data",required=True);p.add_argument("--identifier",type=lambda x:int(x,0))
    p.add_argument("--identifier-kind",choices=["id","pid"],default="id")
    p.add_argument("--checksum",type=lambda x:int(x,0))
    p.add_argument("--profile",default="configs/tle9877_sample.json")
    p=sub.add_parser("lin-mock");p.add_argument("--scenario",default="configs/tle9877_lin_mock.json")
    p.add_argument("--output-dir",help="new output directory; default creates a unique results/lin-mock package")
    p.add_argument("--profile",default="configs/tle9877_sample.json")
    for name,default in [("run","configs/rlc_baseline.json"),("sweep","configs/rlc_sweep.json")]:
        p=sub.add_parser(name);p.add_argument("--config",default=default)
    for name in ["report","verify"]:
        p=sub.add_parser(name);p.add_argument("--run-dir",required=True)
    p=sub.add_parser("analyze-waveforms")
    p.add_argument("--intake",required=True);p.add_argument("--input-dir",required=True)
    p.add_argument("--output-dir",required=True)
    p=sub.add_parser("verify-waveforms");p.add_argument("--run-dir",required=True)
    p.add_argument("--write",action="store_true",help="save verification.json; default read-only")
    p=sub.add_parser("analyze-field-data")
    p.add_argument("--intake",required=True);p.add_argument("--input-dir",required=True)
    p.add_argument("--output-dir",required=True)
    p=sub.add_parser("verify-field-data");p.add_argument("--run-dir",required=True)
    p.add_argument("--write",action="store_true",help="save verification.json; default read-only")
    p=sub.add_parser("diagnose-waveforms")
    p.add_argument("--source-run",required=True);p.add_argument("--rules",required=True)
    p.add_argument("--output-dir",required=True)
    p=sub.add_parser("explain-waveforms")
    p.add_argument("--run-dir",required=True);p.add_argument("--response",required=True)
    p.add_argument("--output-dir",required=True)
    p=sub.add_parser("verify-diagnosis");p.add_argument("--run-dir",required=True)
    p.add_argument("--write",action="store_true")
    p=sub.add_parser("analyze-boost")
    p.add_argument("--source-run",required=True,action="append")
    p.add_argument("--output-dir",required=True);p.add_argument("--service")
    p.add_argument("--previous")
    p.add_argument("--plan-dir",help="include and verify a completed human-confirmed control plan")
    p=sub.add_parser("plan-boost")
    p.add_argument("--analysis-run",required=True);p.add_argument("--action",choices=["repeat","baseline","late"],required=True)
    p.add_argument("--output-dir",required=True)
    p=sub.add_parser("execute-boost-plan")
    p.add_argument("--plan-dir",required=True);p.add_argument("--confirm",required=True)
    p.add_argument("--confirmed-by",required=True)
    p=sub.add_parser("verify-boost-ai");p.add_argument("--run-dir",required=True)
    p.add_argument("--write",action="store_true")
    p=sub.add_parser("demo-boost");p.add_argument("--port",type=int,default=8765)
    p.add_argument("--session-dir",help="resume a saved, idle demo session without running simulations")
    for name in ("agent", "agent-boost"):
        p=sub.add_parser(name);p.add_argument("--port",type=int,default=8767)
        p.add_argument("--session-dir",help="resume an idle Agent session")
        p.add_argument("--case",choices=["boost_input_disturbance","oscilloscope_tu","rectifier_diode_open"],default="boost_input_disturbance")
    for name in ("verify-agent", "verify-boost-agent"):
        p=sub.add_parser(name);p.add_argument("--run-dir",required=True);p.add_argument("--write",action="store_true")
    p=sub.add_parser("compare-rectifier")
    for condition in ("baseline","low-input","heavy-load"):
        p.add_argument("--"+condition,required=True)
    args=parser.parse_args(argv)
    path=None;manifest=None
    try:
        if args.command=='knowledge':
            from .knowledge_cli import dispatch
            _publish({'status':'passed', **dispatch(args)})
            return 0
        if args.command=='pmsm-benchmark':
            from .benchmark_cli import dispatch
            result=dispatch(args.action, resolve_project_file(args.input), args.window_ms, args.expected_sha256)
            _publish(result)
            return 0 if result['status']=='passed' else 1
        if args.command=='pmsm-measured':
            from .pmsm_measured import prepare_measured,query_measured,verify_measured
            output=resolve_project_file(args.output_dir)
            if args.action=='prepare':
                if not args.input_dir: raise ValueError('prepare requires --input-dir')
                result=prepare_measured(output,resolve_project_file(args.input_dir))
            elif args.action=='verify': result=verify_measured(output)
            else:
                if not args.case_id or not args.query_file: raise ValueError('query requires --case-id and --query-file')
                query=json.loads(resolve_project_file(args.query_file).read_text(encoding='utf-8-sig'))
                if set(query)!={'tool','arguments'}: raise ValueError('query requires tool and arguments')
                observation=query_measured(output,args.case_id,query['tool'],query['arguments'])
                result={'status':'failed' if observation['status']=='invalid_query' else 'passed',
                        'record_status':'passed','run_dir':str(output),'query':observation}
            _publish(result,indent=2)
            return 0 if result['status']=='passed' else 1
        if args.command=='pmsm-diagnosis':
            output=resolve_project_file(args.output_dir)
            if args.action == 'screen-pmsg-voltage':
                from .pmsg_voltage_screen import run_screen
                if not args.dataset_dir:
                    raise ValueError('voltage screening requires --dataset-dir')
                result = run_screen(output, resolve_project_file(args.dataset_dir))
                _publish(result, indent=2)
                return 0 if result['status'] == 'passed' else 1
            if args.action == 'qualify-measured-evidence':
                from .pmsm_evidence_qualification import qualify_evidence
                if not args.source_session:
                    raise ValueError('evidence qualification requires --source-session')
                result = qualify_evidence(output, resolve_project_file(args.source_session))
                _publish(result, indent=2)
                return 0 if result['status'] == 'passed' else 1
            if args.action in ('freeze-measured-comparison', 'compare-measured'):
                from .pmsm_diagnosis_comparison import freeze_comparison, run_comparison
                if not args.dataset_dir:
                    raise ValueError('measured comparison requires --dataset-dir')
                operation = freeze_comparison if args.action == 'freeze-measured-comparison' else run_comparison
                result = operation(output, resolve_project_file(args.dataset_dir), resolve_project_file(args.service))
                _publish(result, indent=2)
                return 0 if result['status'] == 'passed' else 1
            from .pmsm_diagnosis import prepare_dataset,run_diagnosis,verify_diagnosis
            if args.action=='prepare':
                if not args.normal_source or not args.anomaly_source: raise ValueError('prepare requires both source records')
                result=prepare_dataset(output,resolve_project_file(args.normal_source),resolve_project_file(args.anomaly_source))
            elif args.action=='run':
                if not args.dataset_dir or not args.case_id: raise ValueError('run requires dataset and case id')
                result=run_diagnosis(output,resolve_project_file(args.dataset_dir),args.case_id,resolve_project_file(args.service),args.query_budget)
            elif args.action=='feedback-check':
                if not args.search_dir: raise ValueError('feedback-check requires a verified search record')
                from .pmsm_feedback_review import run_feedback_review
                result=run_feedback_review(output,resolve_project_file(args.search_dir),resolve_project_file(args.service))
            elif args.action=='review':
                if not args.source_session: raise ValueError('review requires source session')
                from .pmsm_diagnosis import review_session
                result=review_session(output,resolve_project_file(args.source_session))
            else: result=verify_diagnosis(output,write=False)
            _publish(result,indent=2)
            return 0 if result['status']=='passed' and result['record_status']=='passed' else 1
        if args.command=='pmsm-research':
            from .pmsm_research import index_history, run_search, verify_research
            output=resolve_project_file(args.output_dir)
            if args.action=='index': result=index_history(output)
            elif args.action=='verify': result=verify_research(output,write=False)
            else: result=run_search(output,resolve_project_file(args.problem),args.strategy,resolve_project_file(args.service))
            _publish(result,indent=2)
            return 0 if result['status']=='passed' and result.get('record_status')=='passed' else 1
        if args.command=="analyze-field-data":
            from .field_records import analyze_field
            result=analyze_field(resolve_project_file(args.intake),resolve_project_file(args.input_dir),
                                 resolve_project_file(args.output_dir))
            _publish(result,indent=2);return 0 if result['status']=='passed' else 1
        if args.command=="verify-field-data":
            from .field_records import verify_field
            result=verify_field(resolve_project_file(args.run_dir),write=args.write)
            _publish(result,indent=2);return 0 if result['status']=='passed' else 1
        if args.command=="lin-mock":
            from .lin_session import run_mock_scenario
            result=run_mock_scenario(resolve_project_file(args.scenario),
                resolve_project_file(args.output_dir) if args.output_dir else None,
                profile_path=resolve_project_file(args.profile))
            _publish(result,indent=2);return 0 if result["status"]=="passed" else 1
        if args.command in ("check-tle9877","lin-encode","lin-decode"):
            from .tle9877 import check_sample, encode_control, decode_frame
            profile=resolve_project_file(args.profile)
            if args.command=="check-tle9877": result=check_sample(profile,args.current_a)
            elif args.command=="lin-encode": result=encode_control(args.rpm,args.post_set,profile_path=profile)
            else: result=decode_frame(args.frame,args.data,identifier=args.identifier,
                identifier_kind=args.identifier_kind,received_checksum=args.checksum,profile_path=profile)
            _publish(result,indent=2);return 0 if result["status"]=="passed" else 1
        if args.command in ("agent", "agent-boost"):
            from .agent_server import serve
            serve(args.port,resolve_project_file(args.session_dir) if args.session_dir else None,args.case);return 0
        if args.command in ("verify-agent", "verify-boost-agent"):
            from .agent import verify_session
            result=verify_session(resolve_project_file(args.run_dir),write=args.write)
            _publish(result,indent=2);return 0 if result["status"]=="passed" else 1
        if args.command=="demo-boost":
            from .boost_demo import serve
            serve(args.port,resolve_project_file(args.session_dir) if args.session_dir else None);return 0
        if args.command=="analyze-boost":
            from .boost_ai import analyze_boost, confirmation_from_plan
            result=analyze_boost([resolve_project_file(x) for x in args.source_run],resolve_project_file(args.output_dir),
                resolve_project_file(args.service) if args.service else None,
                resolve_project_file(args.previous) if args.previous else None,
                confirmation_from_plan(resolve_project_file(args.plan_dir)) if args.plan_dir else None)
            _publish(result,indent=2);return 0 if result["status"]=="passed" else 1
        if args.command=="plan-boost":
            from .boost_ai import create_plan
            result=create_plan(resolve_project_file(args.analysis_run),args.action,resolve_project_file(args.output_dir))
            _publish(result,indent=2);return 0
        if args.command=="execute-boost-plan":
            from .boost_ai import execute_plan
            result=execute_plan(resolve_project_file(args.plan_dir),args.confirm,args.confirmed_by)
            _publish(result,indent=2);return 0 if result["record_status"]=="passed" and result["experiment_status"]!="error" else 1
        if args.command=="verify-boost-ai":
            from .boost_ai import verify_ai
            result=verify_ai(resolve_project_file(args.run_dir),write=args.write)
            _publish(result,indent=2);return 0 if result["status"]=="passed" else 1
        if args.command == "diagnose-waveforms":
            from .waveform_diagnosis import run_diagnosis
            result=run_diagnosis(resolve_project_file(args.source_run),resolve_project_file(args.rules),resolve_project_file(args.output_dir))
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command == "explain-waveforms":
            from .waveform_diagnosis import attach_explanation
            result=attach_explanation(resolve_project_file(args.run_dir),resolve_project_file(args.response),resolve_project_file(args.output_dir))
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command == "verify-diagnosis":
            from .waveform_diagnosis import verify_diagnosis
            result=verify_diagnosis(resolve_project_file(args.run_dir),write=args.write)
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command == "analyze-waveforms":
            from .external_records import analyze_external
            result=analyze_external(resolve_project_file(args.intake), resolve_project_file(args.input_dir),
                                    resolve_project_file(args.output_dir))
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command == "verify-waveforms":
            from .external_records import verify_external
            result=verify_external(resolve_project_file(args.run_dir),write=args.write)
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command == "prepare-models":
            from .model_assets import prepare_models
            result = prepare_models()
            _publish(result, indent=2)
            return 0 if result["status"] == "passed" else 1
        if args.command in {"list-cases", "validate-case"}:
            from .cases import list_cases, validate_case
            result = list_cases() if args.command == "list-cases" else validate_case(args.case)
            _publish(result, indent=2)
            return 0 if result["status"] == "passed" else 1
        if args.command=="run-case":
            from .case_runner import run_case
            result=run_case(args.case)
            if result.get("error"): _ERROR.set(result["error"])
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command=="practice-model":
            from .model_practice import run_practice

            path, result = run_practice(args.model_file)
            _publish({"status": result["status"], "run_dir": str(path),
                      "source_model": result["source_model"],
                      "error": result.get("error")}, indent=2)
            return 0 if result["status"] == "passed" else 1
        if args.command=="compare-rectifier":
            from .rectifier_comparison import compare_rectifier
            path,result=compare_rectifier(resolve_project_file(args.baseline),resolve_project_file(args.low_input),resolve_project_file(args.heavy_load))
            _publish({"status":result["status"],"run_dir":str(path)})
            return 0 if result["status"]=="passed" else 1
        if args.command=="doctor":
            from .runtime import environment,api_modules
            from .analysis import analyze
            from .reporting import write_report,write_sweep_report
            info=environment();api_modules()
            info.update({"status":"passed","scope":"Python/API imports and installed versions",
                         "workflow_modules_imported":True,"simulation_verified":False,"next_command":".\\lab.ps1 smoke"})
            write_json(RESULTS/"environment.json",info)
            _publish(info,indent=2);return 0
        if args.command=="inspect":
            from .runtime import inspect_model
            with runtime_lock(): info=inspect_model(args.model)
            _publish(info,indent=2);return 0
        if args.command=="verify":
            result=verify_run(resolve_project_file(args.run_dir))
            _publish(result,indent=2)
            return 0 if result["status"]=="passed" else 1
        if args.command=="report":
            from .reporting import write_report,write_sweep_report
            from .versions import record_version_problems
            path=resolve_project_file(args.run_dir)
            manifest=json.loads((path/"manifest.json").read_text(encoding="utf-8"))
            version_problems=record_version_problems(manifest)
            if version_problems:
                raise ValueError("; ".join(version_problems))
            report_names={"report.html","report.md","waveforms.png","response_detail.png","comparison.csv","comparison.png"}
            for rel,expected in manifest.get("artifacts",{}).items():
                if rel in report_names: continue
                artifact=(path/rel).resolve()
                if not artifact.is_relative_to(path) or not artifact.is_file() or sha256(artifact)!=expected:
                    raise ValueError(f"report input changed or missing: {rel}")
            if manifest["kind"]=="sweep": outputs=write_sweep_report(path,manifest)
            elif manifest["kind"]=="run": outputs=write_report(path,manifest)
            elif manifest["kind"]=="comparison" and manifest.get("model")=="single_phase_rectifier":
                from .rectifier_comparison import write_comparison_report
                outputs=write_comparison_report(path,manifest)
            elif manifest["kind"]=="case":
                from .case_runner import write_case_report
                outputs=write_case_report(path,manifest)
            elif manifest["kind"]=="modeling_practice":
                from .model_practice import write_practice_report
                outputs=write_practice_report(path,manifest)
            elif manifest["kind"]=="boost_ai":
                from .boost_ai import write_report as write_boost_ai_report
                write_boost_ai_report(path)
                outputs=[path/"report.html",path/"report.md"]
            else: raise ValueError("report applies to run, sweep or case results")
            for output in outputs:
                output=Path(output).resolve()
                if not output.is_relative_to(path): raise ValueError("report output leaves run directory")
                manifest["artifacts"][output.relative_to(path).as_posix()]=sha256(output)
            report_revision=uuid.uuid4().hex[:8]
            report_hashes={}
            for source in sorted((PROJECT/"src").rglob("*.py")):
                source_relative=source.relative_to(PROJECT/"src")
                target=path/"report_code_snapshot"/report_revision/source_relative
                target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
                relative=target.relative_to(path).as_posix()
                manifest["artifacts"][relative]=sha256(target);report_hashes[source_relative.as_posix()]=sha256(target)
            manifest["report_generator_sha256"]=report_hashes
            manifest["report_regenerated_at"]=now()
            write_json(path/"manifest.json",manifest)
            _publish({"status":"generated","files":[str(p) for p in outputs]},indent=2)
            return 0
        if args.command=="smoke":
            from .runtime import execute_smoke
            path=new_run("smoke")
            with runtime_lock(): manifest=execute_smoke(path)
        elif args.command=="run":
            config=load_config(resolve_project_file(args.config))
            from .runtime import execute_case
            path=new_run("rlc" if config["model"]=="rlc_filter" else config["model"])
            with runtime_lock(): manifest=execute_case(path,config)
        elif args.command=="sweep":
            config=load_config(resolve_project_file(args.config),sweep=True)
            from .runtime import execute_sweep
            path=new_run("sweep")
            with runtime_lock(): manifest=execute_sweep(path,config)
        _publish({"status":manifest["status"],"run_dir":str(path)})
        return 0 if manifest["status"]=="passed" else 1
    except Exception as exc:
        _ERROR.set({"code":type(exc).__name__,"stage":"execution","message":str(exc)})
        if path is not None and Path(path).is_dir() and args.command in {"smoke","run","sweep"}:
            try:
                manifest=manifest or {"schema_version":1,"kind":args.command,"backend":"virtual_hil","started_at":now()}
                manifest["status"]="error";manifest["error"]=f"{type(exc).__name__}: {exc}"
                note(path,traceback.format_exc());finalize(path,manifest)
                _publish({"status":"error","run_dir":str(path)})
            except Exception as record_error:
                print(f"Error record unavailable: {record_error}",file=sys.stderr)
        print(f"ERROR: {type(exc).__name__}: {exc}",file=sys.stderr);return 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--json' not in argv:
        return _run(argv)
    from .protocol import command_name, decorate, emit, progress_to_stderr, response
    argv = [a for a in argv if a != '--json']
    command = command_name(argv)
    results = []
    result_token = _RESULT.set(results)
    error_token = _ERROR.set(None)
    failure = None
    try:
        with progress_to_stderr() as output:
            try:
                code = _run(argv)
            except SystemExit as exc:
                code = int(exc.code or 0)
                if code:
                    failure = {'code':'invalid_arguments','stage':'arguments','message':'Invalid command arguments; details on stderr.'}
                else:
                    results.append({'status':'passed','help_on_stderr':True})
            except Exception as exc:
                code = 2
                traceback.print_exc(file=sys.stderr)
                failure = {'code':type(exc).__name__,'stage':'execution','message':str(exc)}
            failure = failure or _ERROR.get()
            data = results[-1] if results else {'status':'error' if code else 'passed'}
            try:
                value = decorate(command, data, argv, PROJECT, failure)
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                code = 2
                value = response(command, status='error', error={
                    'code':type(exc).__name__,'stage':'response','message':str(exc)})
        try:
            emit(value, output)
        except (TypeError, ValueError) as exc:
            emit(response(command, status='error', error={'code':'serialization_error','stage':'response','message':str(exc)}), output)
            return 2
        return code
    finally:
        _RESULT.reset(result_token)
        _ERROR.reset(error_token)
