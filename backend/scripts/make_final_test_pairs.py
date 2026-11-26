"""
rPPG 개선 ③ 최종 시험 쌍 목록 (docs/rppg-region-preregistration.md 4절). 표준 라이브러리만 써서 Windows 파이썬으로도 돈다.

  python backend/scripts/make_final_test_pairs.py --filelist D:/Deepfake_Datasets/FaceForensics++/filelist.json \
      --split docs/stage5/ffpp_split.json --out docs/rppg-region/final_test_pairs.json

- 남은 묶음 = FF++ 쌍 목록(filelist.json)에서 4-1 번호가 든 묶음과 ①(5단계 학습)·②(5단계 시험) 묶음을 뺀 나머지.
  filelist.json 순서대로 놓고 **시드 1**로 섞은 앞 **50묶음(100쌍)**. 조작 방식: FaceShifter·Face2Face·NeuralTextures(처음 보는 방식).
- 이 목록은 **받기 전에** 커밋한다. 받은 뒤에는 신호만 저장하고 13주차 고정(변경: 14주차 초) 전까지 결과를 열지 않는다.
"""
import argparse
import json
import random
from pathlib import Path

SEED, GROUPS = 1, 50
MANIPULATIONS = ['FaceShifter', 'Face2Face', 'NeuralTextures']


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--filelist', type=Path, required=True)
    parser.add_argument('--split', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    groups = json.loads(args.filelist.read_text(encoding='utf-8'))
    split = json.loads(args.split.read_text(encoding='utf-8'))
    used = {i for key in ('train_old25', 'train_new', 'test') for p in split[key] for i in p.split('_')}
    remaining = [g for g in groups if not (set(g) & used)]
    rng = random.Random(SEED)
    rng.shuffle(remaining)
    chosen = remaining[:GROUPS]
    pairs = [p for a, b in chosen for p in (f'{a}_{b}', f'{b}_{a}')]
    assert not ({i for p in pairs for i in p.split('_')} & used), '①②와 번호가 겹침'
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        'rule': 'docs/rppg-region-preregistration.md 4절 — 남은 묶음을 filelist 순서대로 놓고 시드 1로 섞은 앞 50묶음',
        'seed': SEED, 'groups_total': len(groups), 'groups_remaining': len(remaining),
        'manipulations': MANIPULATIONS, 'pairs': pairs,
    }, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'묶음 {len(groups)}개 중 남은 {len(remaining)}개에서 {GROUPS}묶음({len(pairs)}쌍) → {args.out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
