"""
5-6 시스템 최종 평가 (④) — docs/rppg-region-preregistration.md 4절, docs/backend-plan.md 0-1. 컨테이너에서 실행한다. **최종 버전 고정 뒤 한 번만.**

  python -m scripts.final_eval run       영상마다 서비스와 같은 분석을 돌려 기록만 한다(값은 찍지 않음, 끊겨도 이어서)
  python -m scripts.final_eval report    고정된 설정(settings.py·p_rppg_model.json)으로 판정을 내고 지표를 계산한다

- 대상: Celeb-DF 평가 세트 List_of_testing_videos.txt 518편(첫 칸 1 = 진짜, 0 = 가짜) + 팀원 영상(out/team_videos/, 모두 진짜).
  팀원 영상 파일 이름은 p1_webcam_still.mp4처럼 '사람_…'(첫 '_' 앞이 사람, 사람별로 나눠 보고).
- 분석은 서비스와 같은 함수: 메인 모델(analysis.main_model), 얼굴 추적·부위별 신호(rppg_region.regions — 서비스 추적과 같은 값),
  특징 6개·SQI(서비스 함수), 부위 간 비교 특징(rppg_region.compare), 판정(analysis.fusion.fuse).
  얼굴 검출률이 기준 미만이면 서비스처럼 '분석 불가'로 세고 지표에서는 뺀다(개수 보고).
- 지표(사전 등록 1·2절): 진짜 오판율(진짜 → 가짜·보류), 가짜 놓침률(가짜 → 진짜), 보류 비율 — 편수와 윌슨 95% 신뢰구간.
  메인 모델 단독(판정선만) vs 최종 규칙. 참고 판정선 0.4·0.5·0.6도 같은 표로(주 결과는 0.7, 변경 기록 2026-11-29). 참고: AUC(P_model, P_rppg, S, 고정 가중치 S), SQI 구간별, 메인 진짜 → 보류로 올린 가짜·진짜 수.
- 평가 뒤에는 설정을 바꿔 다시 평가하지 않는다.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from analysis import fusion, p_rppg as p_rppg_model, rppg_features, settings, sqi
from analysis.stream_info import stream_info
from analysis.video_meta import read_video_meta
from rppg_region import compare, regions
from scripts.rederive_baseline import wilson

OUT = Path('/app/out/final_eval')
RAW = OUT / 'raw.jsonl'
REFERENCE_LINES = (0.4, 0.5, 0.6)  # 참고로만 보고하는 메인 판정선(주 결과는 settings.MAIN_FAKE_MIN = 0.7)
REPORT = OUT / 'report.json'
TEAM_DIR = Path('/app/out/team_videos')
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.mkv', '.avi', '.m4v'}


def targets() -> list[dict]:
    items = []
    for line in (settings.CELEBDF_DIR / 'List_of_testing_videos.txt').read_text(encoding='utf-8').splitlines():
        if line.strip():
            flag, rel = line.split()
            items.append({'video': rel, 'source': 'celebdf', 'label': 'real' if flag == '1' else 'fake',
                          'path': str(settings.CELEBDF_DIR / rel)})
    if TEAM_DIR.exists():
        for p in sorted(TEAM_DIR.iterdir()):
            if p.suffix.lower() in VIDEO_EXT:
                items.append({'video': f'team/{p.name}', 'source': 'team', 'label': 'real', 'path': str(p),
                              'person': p.stem.split('_')[0]})
    return items


def analyze(model, item: dict) -> dict:
    path = Path(item['path'])
    meta = read_video_meta(path)
    if meta is None:
        return {'failed': '영상을 열 수 없음'}
    row = {'duration_sec': round(meta.duration_sec, 2), 'codec': meta.codec, 'width': meta.width, 'height': meta.height,
           'fps': round(meta.fps, 3)}
    if meta.duration_sec < settings.MIN_DURATION_SEC:
        return {**row, 'failed': '10초 미만'}
    prepared = model.prepare(str(path), meta=meta)
    row['face_rate'] = round(prepared.stats.face_rate, 4)
    if prepared.stats.face_rate < settings.MAIN_MODEL_MIN_FACE_RATE:
        return {**row, 'failed': '얼굴 미검출'}
    result = model.score(prepared)
    max_frames = int(round(settings.RPPG_MAX_ANALYSIS_SEC * meta.fps)) if meta.fps else None
    traces = regions.extract(path, meta, max_frames=max_frames)
    npz = OUT / 'signals' / (item['video'].replace('/', '__').rsplit('.', 1)[0] + '.npz')
    regions.save_npz(traces, npz)
    try:
        features = rppg_features.compute(traces.service)
        quality = sqi.compute(traces.service, meta.codec, stream_info(path, meta))
        region_values = compare.compute(regions.load_npz(npz))
    except ValueError:  # 추적된 프레임이 너무 적어 필터를 쓸 수 없음 — 서비스도 이 경우 '분석 불가'(예상하지 못한 오류)로 끝난다
        return {**row, 'p_model': round(result.p_model, 4), 'tracked_rate': round(traces.service.tracked_rate, 4),
                'failed': 'rPPG 계산 불가(얼굴 추적 부족)'}

    def clean(v):
        return None if v is None or (isinstance(v, float) and v != v) else float(v)

    return {**row, 'p_model': round(result.p_model, 4), 'p_model_std': round(result.p_model_std, 4),
            'tracked_rate': round(traces.service.tracked_rate, 4),
            'hr_bpm': None if features.hr_bpm is None else round(features.hr_bpm, 2),
            'features': {k: clean(v) for k, v in features.values.items()},
            'region_features': {k: clean(region_values.get(k)) for k in compare.FEATURE_KEYS},
            'sqi': {'value': round(quality.value, 4), 'grade': quality.grade,
                    'components': {k: round(v, 4) for k, v in quality.components.items()}},
            'npz': str(npz.relative_to(OUT))}


def run() -> int:
    from analysis.main_model import MainModel

    OUT.mkdir(parents=True, exist_ok=True)
    done = set()
    if RAW.exists():
        done = {json.loads(line)['video'] for line in RAW.read_text(encoding='utf-8').splitlines() if line.strip()}
    items = targets()
    print(f'대상 {len(items)}편(Celeb-DF {sum(i["source"] == "celebdf" for i in items)}, 팀원 {sum(i["source"] == "team" for i in items)}), '
          f'이미 기록 {len(done)}편', flush=True)
    model = MainModel()
    for n, item in enumerate(items, 1):
        if item['video'] in done:
            continue
        row = {k: v for k, v in item.items() if k != 'path'}
        row.update(analyze(model, item))
        row['analyzed_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
        with RAW.open('a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(f'  [{n}/{len(items)}] {item["video"]}', flush=True)  # 값은 찍지 않는다
    print(f'완료 → {RAW}')
    return 0


def rates(verdicts: list[str], labels: list[str]) -> dict:
    v, y = np.array(verdicts), np.array(labels)
    real, fake = y == 'real', y == 'fake'
    out = {}
    for key, k, n in (('real_misjudge', int((real & (v != 'real')).sum()), int(real.sum())),
                      ('fake_miss', int((fake & (v == 'real')).sum()), int(fake.sum())),
                      ('hold', int((v == 'hold').sum()), len(v))):
        out[key] = {'k': k, 'n': n, 'rate': round(k / n, 4) if n else None, 'ci95': wilson(k, n)}
    return out


def auc(scores: np.ndarray, labels: np.ndarray) -> float | None:
    real, fake = scores[labels == 'real'], scores[labels == 'fake']
    if len(real) == 0 or len(fake) == 0:
        return None
    d = fake[:, None] - real[None, :]
    return round(float(((d > 0) + 0.5 * (d == 0)).mean()), 4)


def report() -> int:
    rows = [json.loads(line) for line in RAW.read_text(encoding='utf-8').splitlines() if line.strip()]
    model = p_rppg_model.load_model()
    names = model['features']
    failed = [r for r in rows if 'failed' in r]
    ok = [r for r in rows if 'failed' not in r]
    for r in ok:
        values = {**r['features'], **r['region_features']}
        r['p_rppg'] = float(p_rppg_model.predict(model, np.array([[np.nan if values.get(n) is None else values[n] for n in names]]))[0])
        o = fusion.fuse(r['p_model'], r['p_rppg'], r['sqi']['value'])
        r['main_verdict'], r['verdict'], r['hold_reason'], r['score'] = o.main_verdict, o.verdict, o.hold_reason, o.score
        r['score_fixed_w'] = (1 - settings.ALPHA) * r['p_model'] + settings.ALPHA * r['p_rppg']
    # 참고 판정선(사전 등록 변경 기록 2026-11-29, ④를 열기 전): 메인 판정선만 바꾸고 τ·상충·SQI 하한은 그대로
    fixed_line = settings.MAIN_FAKE_MIN
    try:
        for t in REFERENCE_LINES:
            settings.MAIN_FAKE_MIN = t
            for r in ok:
                o = fusion.fuse(r['p_model'], r['p_rppg'], r['sqi']['value'])
                r[f'ref_{t}'] = (o.main_verdict, o.verdict)
    finally:
        settings.MAIN_FAKE_MIN = fixed_line

    def block(sub: list[dict]) -> dict:
        if not sub:
            return {'n': 0}
        y = [r['label'] for r in sub]
        ya = np.array(y)
        reliable = np.array([r['sqi']['value'] >= settings.SQI_MIN for r in sub])
        return {
            'n': len(sub), 'n_real': y.count('real'), 'n_fake': y.count('fake'), 'n_sqi_ok': int(reliable.sum()),
            'main_only': rates([r['main_verdict'] for r in sub], y),
            'final_rule': rates([r['verdict'] for r in sub], y),
            'raised_to_hold': {'fake': sum(r['hold_reason'] == 'rppg_anomaly' and r['label'] == 'fake' for r in sub),
                               'real': sum(r['hold_reason'] == 'rppg_anomaly' and r['label'] == 'real' for r in sub)},
            'conflict_hold': {'fake': sum(r['hold_reason'] == 'conflict' and r['label'] == 'fake' for r in sub),
                              'real': sum(r['hold_reason'] == 'conflict' and r['label'] == 'real' for r in sub)},
            'auc': {'p_model': auc(np.array([r['p_model'] for r in sub]), ya),
                    'p_rppg': auc(np.array([r['p_rppg'] for r in sub]), ya),
                    'p_rppg_sqi_ok': auc(np.array([r['p_rppg'] for r in sub])[reliable], ya[reliable]),
                    'score_sqi_weighted': auc(np.array([r['score'] for r in sub]), ya),
                    'score_fixed_w': auc(np.array([r['score_fixed_w'] for r in sub]), ya)},
            'reference_lines': {str(t): {'main_only': rates([r[f'ref_{t}'][0] for r in sub], y),
                                         'final_rule': rates([r[f'ref_{t}'][1] for r in sub], y)} for t in REFERENCE_LINES},
        }

    cel = [r for r in ok if r['source'] == 'celebdf']
    team = [r for r in ok if r['source'] == 'team']
    result = {
        'rule': 'docs/rppg-region-preregistration.md 3·4절, 최종 버전 설정', 'evaluated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'settings': {**fusion.thresholds(), 'p_rppg_features': names},
        'failed': {'celebdf': sum(r['source'] == 'celebdf' for r in failed), 'team': sum(r['source'] == 'team' for r in failed),
                   'reasons': sorted({r['failed'] for r in failed})},
        'celebdf': block(cel),
        'celebdf_sqi_ok': block([r for r in cel if r['sqi']['value'] >= settings.SQI_MIN]),
        'celebdf_sqi_low': block([r for r in cel if r['sqi']['value'] < settings.SQI_MIN]),
        'team': block(team),
        'team_videos': [{'video': r['video'], 'person': r.get('person'), 'p_model': r['p_model'], 'p_rppg': round(r['p_rppg'], 4),
                         'sqi': r['sqi']['value'], 'main_verdict': r['main_verdict'], 'verdict': r['verdict'],
                         'hold_reason': r['hold_reason']} for r in team],
    }
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    def line(name, m):
        f = lambda x: f'{x["k"]:>3}/{x["n"]:<3} {x["rate"]:6.1%} [{x["ci95"][0]:.1%}, {x["ci95"][1]:.1%}]' if x['n'] else '—'
        print(f'  {name:<10} 진짜 오판 {f(m["real_misjudge"])}  가짜 놓침 {f(m["fake_miss"])}  보류 {f(m["hold"])}')

    print(f'분석 불가 {len(failed)}편 {result["failed"]}')
    for key, title in (('celebdf', 'Celeb-DF 518'), ('celebdf_sqi_ok', 'Celeb-DF SQI ≥ 하한'), ('celebdf_sqi_low', 'Celeb-DF SQI < 하한'), ('team', '팀원 영상')):
        b = result[key]
        if not b['n']:
            continue
        print(f'\n{title}: {b["n"]}편(진짜 {b["n_real"]}, 가짜 {b["n_fake"]}, SQI ≥ 하한 {b["n_sqi_ok"]})')
        line('메인 단독', b['main_only'])
        line('최종 규칙', b['final_rule'])
        print(f'  rPPG 이상 신호로 보류: 가짜 {b["raised_to_hold"]["fake"]} / 진짜 {b["raised_to_hold"]["real"]}, '
              f'상충 보류: 가짜 {b["conflict_hold"]["fake"]} / 진짜 {b["conflict_hold"]["real"]}')
        print(f'  AUC {b["auc"]}')
        for t, m in b['reference_lines'].items():
            print(f'  (참고 판정선 {t})')
            line('메인 단독', m['main_only'])
            line('최종 규칙', m['final_rule'])
    for t in result['team_videos']:
        print(f'  {t["video"]:<32} P_model {t["p_model"]:.2f} P_rppg {t["p_rppg"]:.2f} SQI {t["sqi"]:.2f} → 메인 {t["main_verdict"]} / 최종 {t["verdict"]}')
    print(f'\n저장: {REPORT}')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=('run', 'report'))
    args = parser.parse_args()
    return run() if args.command == 'run' else report()


if __name__ == '__main__':
    raise SystemExit(main())
