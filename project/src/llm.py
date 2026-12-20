"""Minimal real Responses-API harness. Credentials never enter request logs."""
from pathlib import Path
import os,json,tomllib,time,hashlib
from datetime import datetime,timezone
from model import write_json

def connection(args):
    if args.local_codex_profile:
        base=Path(args.local_codex_profile).expanduser()
        config=tomllib.loads((base/'config.toml').read_text(encoding='utf-8-sig'))
        p=config.get('model_providers',{}).get(config.get('model_provider'),{})
        key=p.get('experimental_bearer_token') or os.getenv(p.get('env_key','OPENAI_API_KEY'))
        if not key and (base/'auth.json').exists():key=json.loads((base/'auth.json').read_text(encoding='utf-8-sig')).get('OPENAI_API_KEY')
        if not p.get('base_url') or not key:raise ValueError('Profile does not contain a usable API provider; use --llm-config')
        return dict(base_url=p['base_url'],model=args.llm_model or config['model'],api_key=key)
    config=json.loads(Path(args.llm_config).read_text(encoding='utf-8-sig')) if args.llm_config else {}
    base=config.get('base_url',os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'))
    model=args.llm_model or config.get('model') or os.getenv('WATER_LLM_MODEL')
    key=os.getenv(config.get('key_env','OPENAI_API_KEY'))
    if not model or not key:raise ValueError('Configure model and key environment variable, or use --local-codex-profile')
    return dict(base_url=base,model=model,api_key=key)

def call(args,root,out,step,skill,evidence,instruction):
    skill_path=root/'skills'/skill/'SKILL.md'
    skill_relative=skill_path.relative_to(root).as_posix()
    call_dir=out/'llm'/step
    request=call_dir/'request.json';response=call_dir/'response.json'
    if args.reuse_llm and response.exists():
        previous=json.loads(response.read_text(encoding='utf-8'))
        if previous.get('output_withheld'):
            raise ValueError('This public archive omits generated briefs. Use fresh model credentials for A.')
        return previous['output'],dict(step=step,skill=skill_relative,model=previous['response_model'],
            reused=True,source=response.relative_to(root).as_posix())

    from openai import OpenAI
    skill_text=skill_path.read_text(encoding='utf-8')
    payload=dict(step=step,skill=skill_relative,skill_sha256=hashlib.sha256(skill_text.encode('utf-8')).hexdigest(),
                 skill_text=skill_text,evidence=evidence,instruction=instruction)
    write_json(request,payload)
    cfg=connection(args);client=OpenAI(**{k:v for k,v in cfg.items() if k!='model'},timeout=180,max_retries=0)
    started=datetime.now(timezone.utc).isoformat();tick=time.perf_counter()
    r=client.responses.create(model=cfg['model'],input=[
        dict(role='system',content='遵循给定 Skill。只根据证据回答。不得伪造数值、路径、调用或运行。诊断时仅输出合法 JSON，不含代码块。'),
        dict(role='user',content=json.dumps(payload,ensure_ascii=False))],max_output_tokens=6000)
    record=dict(started_utc=started,elapsed_s=time.perf_counter()-tick,requested_model=cfg['model'],response_model=r.model,
                response_id=r.id,base_url=cfg['base_url'],output=r.output_text,
                usage=r.usage.model_dump() if r.usage else None)
    write_json(response,record)
    return r.output_text,dict(step=step,skill=payload['skill'],skill_sha256=payload['skill_sha256'],model=r.model,
        requested_model=cfg['model'],started_utc=started,elapsed_s=record['elapsed_s'],reused=False,
        request=request.relative_to(root).as_posix(),response=response.relative_to(root).as_posix())
