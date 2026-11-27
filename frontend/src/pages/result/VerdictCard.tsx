import { InfoTip } from '@/components/common/InfoTip';
import { formatScore } from '@/lib/format';
import { TERMS } from '@/lib/terms';
import { HOLD_REASON_META, REVIEW_STATE_META, reviewStateOf, VERDICT_META } from '@/lib/verdict';
import type { DoneResult, HoldResult } from '@/types/api';
import { ScoreGauge } from './ScoreGauge';

interface Props {
  result: DoneResult | HoldResult;
}

/**
 * SCR-03 ① 최종 판정 카드 — 화면에서 가장 먼저 읽히는 자리.
 * 판정 라벨과 자연어 해석, 판정을 낸 메인 모델 점수 P_model과 판정선을 보여 준다. 참고 점수 S는 작게 덧붙인다.
 * SCR-07에서는 보류 변형으로 그린다: '판단 보류' 옆에 검토 상태, 보류 이유(두 축 상충 / rPPG 이상 신호), S는 '—'.
 */
export function VerdictCard({ result }: Props) {
  const meta = VERDICT_META[result.verdict];
  const t = result.thresholds;

  return (
    <section className={`verdict-hero verdict-hero--${result.verdict}`} aria-label="최종 판정">
      <div className="verdict-hero__main">
        <p className="verdict-hero__eyebrow">최종 판정</p>
        <p className="verdict-hero__label">
          <span aria-hidden="true">{meta.symbol}</span>
          {meta.label}
          {result.result_type === 'hold' && <small>{REVIEW_STATE_META[reviewStateOf(result.review)].label}</small>}
        </p>
        <p className="verdict-hero__text">{result.interpretation}</p>
        {result.result_type === 'done' && result.rppg_low_contribution && (
          <p className="verdict-hero__flag">
            <span aria-hidden="true">△ </span>rPPG 미반영(신호 품질 낮음) — 메인 모델 판정
          </p>
        )}
        {result.p_rppg_provisional && (
          <p className="verdict-hero__flag verdict-hero__flag--info">
            <span aria-hidden="true">ⓘ </span>P_rppg 분류기 미적용(5단계 예정) — 임시로 메인 모델 값 사용. rPPG는 판정에 영향을 주지 않습니다.
          </p>
        )}
      </div>

      <div className="verdict-hero__score">
        <p className="verdict-hero__eyebrow">
          {TERMS.pModel.label} {TERMS.pModel.term}
          <InfoTip label={TERMS.pModel.label}>{TERMS.pModel.help}</InfoTip>
        </p>
        <p className="verdict-hero__value">{formatScore(result.p_model)}</p>
        <ScoreGauge value={result.p_model} line={t.main_fake_min} />
        <p className="verdict-hero__zone">
          {result.result_type === 'hold'
            ? `판단 보류 — ${HOLD_REASON_META[result.hold_reason].label}`
            : `메인 모델 판정선 ${formatScore(t.main_fake_min)} ${result.p_model >= t.main_fake_min ? '이상 → 가짜' : '미만 → 진짜'}`}
        </p>
        <p className="verdict-hero__zone">
          {TERMS.score.label} {TERMS.score.term} {result.score === null ? '—' : formatScore(result.score)} (판정에 쓰지 않음)
          <InfoTip label={TERMS.score.label}>{TERMS.score.help}</InfoTip>
        </p>
      </div>
    </section>
  );
}
