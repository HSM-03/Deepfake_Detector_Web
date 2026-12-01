"""
최종 결과 그림 (README·보고서용) — 얼굴 이미지는 없다. 결과 파일만 읽어 그린다(다시 계산하지 않는다).

  위 1: ③ rPPG 최종 시험 AUC — out/rppg_region/final_test_result.json (조작 방식별, 95% 신뢰구간)
  위 2: ④ 시스템 최종 평가 판정선별 두 오류 — out/final_eval/report.json (Celeb-DF, 최종 규칙, Wilson 95% 신뢰구간)

  python -m scripts.plot_final_results --font /fonts/malgun.ttf --out-dir ../docs/figures
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402

FINAL_TEST = Path('/app/out/rppg_region/final_test_result.json')
FINAL_EVAL = Path('/app/out/final_eval/report.json')

BLUE, ORANGE, GREEN, GRAY = '#2563eb', '#ea7317', '#16a34a', '#64748b'
METHODS = [('FaceShifter', '얼굴 교체'), ('Face2Face', '표정 재연'), ('NeuralTextures', '입 주변 조작')]
MODELS = [('service', '서비스 모델 (기존 특징 6개)', BLUE), ('new2', '부위 간 비교 특징 2개', ORANGE),
          ('comb8', '합친 8개 (후속 과제)', GREEN)]


def style(ax):
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.spines['left'].set_color('#cbd5e1')
    ax.spines['bottom'].set_color('#cbd5e1')
    ax.tick_params(colors='#334155')
    ax.grid(axis='y', color='#e2e8f0', linewidth=0.8)
    ax.set_axisbelow(True)


def plot_final_test(out: Path):
    r = json.loads(FINAL_TEST.read_text(encoding='utf-8'))['final']
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    x = np.arange(len(METHODS))
    width = 0.26
    for i, (key, label, color) in enumerate(MODELS):
        aucs = [r[m]['auc'][key] for m, _ in METHODS]
        ci = np.array([r[m]['ci95'][key] for m, _ in METHODS])
        err = np.array([np.array(aucs) - ci[:, 0], ci[:, 1] - np.array(aucs)])
        bars = ax.bar(x + (i - 1) * width, aucs, width, label=label, color=color, yerr=err, capsize=3,
                      error_kw={'ecolor': '#1e293b', 'elinewidth': 1})
        for b, v in zip(bars, aucs):
            ax.text(b.get_x() + b.get_width() / 2, 0.03, f'{v:.2f}', ha='center', va='bottom', color='white',
                    fontsize=9, fontweight='bold')
    ax.axhline(0.5, color=GRAY, linestyle='--', linewidth=1)
    ax.text(len(METHODS) - 0.5, 0.51, '0.5 = 무작위', ha='right', va='bottom', color=GRAY, fontsize=9)
    ax.set_xticks(x, [f'{m}\n({k})' for m, k in METHODS])
    ax.set_ylim(0, 1)
    ax.set_ylabel('AUC')
    pairs = [r[m]['pairs'] for m, _ in METHODS]
    n = f'각 {min(pairs)}~{max(pairs)}쌍' if min(pairs) != max(pairs) else f'각 {pairs[0]}쌍'
    ax.set_title(f'③ rPPG 최종 시험 — 학습 때 안 본 조작 방식 (FF++ c0, {n}, 95% 신뢰구간)', fontsize=11, loc='left')
    ax.legend(frameon=False, fontsize=9, loc='upper right', ncol=1)
    style(ax)
    fig.tight_layout()
    fig.savefig(out, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def plot_tradeoff(out: Path):
    r = json.loads(FINAL_EVAL.read_text(encoding='utf-8'))['celebdf']
    lines = sorted(r['reference_lines'], key=float)
    op = r['final_rule']
    thresholds = [float(t) for t in lines] + [0.7]
    blocks = [r['reference_lines'][t]['final_rule'] for t in lines] + [op]
    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    for key, label, color in (('real_misjudge', '진짜 오판율 (진짜 → 가짜·보류)', BLUE),
                              ('fake_miss', '가짜 놓침률 (가짜 → 진짜)', ORANGE)):
        rate = np.array([b[key]['rate'] for b in blocks]) * 100
        lo = np.array([b[key]['ci95'][0] for b in blocks]) * 100
        hi = np.array([b[key]['ci95'][1] for b in blocks]) * 100
        ax.fill_between(thresholds, lo, hi, color=color, alpha=0.12, linewidth=0)
        ax.plot(thresholds, rate, marker='o', color=color, linewidth=2, label=label)
        for t, v in zip(thresholds, rate):
            ax.annotate(f'{v:.1f}%', (t, v), textcoords='offset points', xytext=(0, 8), ha='center', fontsize=9,
                        color=color)
    ax.axhline(10, color=GRAY, linestyle='--', linewidth=1)
    ax.text(0.395, 10.8, '진짜 오판 상한 10% (서비스 목표)', color=GRAY, fontsize=9)
    ax.axvspan(0.68, 0.72, color='#fde68a', alpha=0.35, linewidth=0)
    ax.set_xticks(thresholds, [f'{t:.1f}' + (' (운영)' if t == 0.7 else ' (참고)') for t in thresholds])
    ax.set_xlim(0.37, 0.73)
    ax.set_ylim(0, 70)
    ax.set_xlabel('메인 모델 판정선 (P_model ≥ 판정선 → 가짜)')
    ax.set_ylabel('비율 (%)')
    ax.set_title(f'④ 시스템 최종 평가 — Celeb-DF {r["n"]}편 (진짜 {r["n_real"]}, 가짜 {r["n_fake"]}), 최종 규칙',
                 fontsize=11, loc='left')
    ax.legend(frameon=False, fontsize=9, loc='upper center')
    style(ax)
    fig.tight_layout()
    fig.savefig(out, bbox_inches='tight', facecolor='white')
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description='최종 결과 그림')
    parser.add_argument('--font', type=Path, help='한글 글꼴 파일(예: 맑은 고딕)')
    parser.add_argument('--out-dir', type=Path, default=Path('../docs/figures'))
    args = parser.parse_args()
    if args.font:
        font_manager.fontManager.addfont(str(args.font))
        plt.rcParams['font.family'] = font_manager.FontProperties(fname=str(args.font)).get_name()
    plt.rcParams['axes.unicode_minus'] = False
    args.out_dir.mkdir(parents=True, exist_ok=True)
    plot_final_test(args.out_dir / 'final_test_auc.png')
    plot_tradeoff(args.out_dir / 'final_eval_tradeoff.png')
    print('저장:', args.out_dir / 'final_test_auc.png', args.out_dir / 'final_eval_tradeoff.png')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
