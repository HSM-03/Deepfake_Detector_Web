"""
rPPG 개선 작업 2 — FF++ ①② 받기 묶음 만들기 (docs/rppg-region-preregistration.md 4절). 표준 라이브러리만 써서 Windows 파이썬으로도 돈다.

  python backend/scripts/make_region_batches.py --split docs/stage5/ffpp_split.json --out backend/out/rppg_region/batches
  python backend/scripts/make_region_batches.py --final docs/rppg-region/final_test_pairs.json --out backend/out/rppg_region/batches
      ③ 최종 시험 묶음(final_01~04, 25쌍씩 × FaceShifter·Face2Face·NeuralTextures) — 신호는 봉인 기록에만 저장한다

- ① 학습 = 5단계 학습 쌍(train_old25 + train_new, 125쌍) × Deepfakes·FaceSwap
- ② 개발 검증 = 5단계 시험 쌍(test, 100쌍) × Deepfakes·FaceShifter·Face2Face·NeuralTextures
- 새로 고르는 쌍은 없다(5단계 쌍 목록 그대로). ③ 최종 시험 목록은 이 스크립트가 만들지 않는다(사전 등록 4절, 받기 전에 따로 커밋).
- 묶음 하나 = 25쌍. ①은 영상 75편(약 7GB), ②는 125편(약 12GB) — 받기 → 신호 저장 → 삭제를 묶음 단위로 한다.
"""
import argparse
import json
from pathlib import Path

PER_BATCH = 25
ROLES = {
    'train': ('①', ('Deepfakes', 'FaceSwap')),
    'dev': ('②', ('Deepfakes', 'FaceShifter', 'Face2Face', 'NeuralTextures')),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--split', type=Path)
    parser.add_argument('--final', type=Path, help='③ 최종 시험 쌍 목록(docs/rppg-region/final_test_pairs.json)')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    if args.final:
        final = json.loads(args.final.read_text(encoding='utf-8'))
        args.out.mkdir(parents=True, exist_ok=True)
        pairs = final['pairs']
        for i in range(0, len(pairs), PER_BATCH):
            path = args.out / f'final_{i // PER_BATCH + 1:02d}.json'
            path.write_text(json.dumps({'role': '③', 'sealed': True, 'manipulations': final['manipulations'],
                                        'pairs': pairs[i:i + PER_BATCH]}) + '\n', encoding='utf-8')
            print(f'{path.name}: ③ {len(pairs[i:i + PER_BATCH])}쌍 × {",".join(final["manipulations"])}')
        return 0
    split = json.loads(args.split.read_text(encoding='utf-8'))
    lists = {'train': split['train_old25'] + split['train_new'], 'dev': split['test']}
    ids = {name: {i for p in pairs for i in p.split('_')} for name, pairs in lists.items()}
    assert not (ids['train'] & ids['dev']), '①②에 같은 번호가 있음'

    args.out.mkdir(parents=True, exist_ok=True)
    for name, pairs in lists.items():
        role, manipulations = ROLES[name]
        for i in range(0, len(pairs), PER_BATCH):
            chunk = pairs[i:i + PER_BATCH]
            path = args.out / f'{name}_{i // PER_BATCH + 1:02d}.json'
            path.write_text(json.dumps({'role': role, 'manipulations': list(manipulations), 'pairs': chunk}) + '\n', encoding='utf-8')
            print(f'{path.name}: {role} {len(chunk)}쌍 × {",".join(manipulations)} → 영상 {len(chunk) * (1 + len(manipulations))}편')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
