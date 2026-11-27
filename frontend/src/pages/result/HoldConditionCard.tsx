import { formatScore } from '@/lib/format';
import { HOLD_REASON_META } from '@/lib/verdict';
import type { HoldResult } from '@/types/api';

interface Props {
  result: Pick<HoldResult, 'p_model' | 'p_rppg' | 'axis_gap' | 'sqi' | 'thresholds' | 'hold_reason'>;
}

/**
 * SCR-07 ①의 보류 조건 — 보류 이유별 조건을 실제 수치로 보여 준다.
 *   두 축 상충:     SQI ≥ 하한 AND P_model ≥ 판정선 AND |P_model − P_rppg| ≥ 상충 임계
 *   rPPG 이상 신호: SQI ≥ 하한 AND P_model < 판정선 AND P_rppg ≥ τ
 */
export function HoldConditionCard({ result }: Props) {
  const { p_model, p_rppg, axis_gap, sqi, thresholds: t, hold_reason } = result;
  const f = formatScore;
  const quality = { met: sqi.value >= t.sqi_min, title: '신호 품질은 충분합니다', detail: `SQI ${f(sqi.value)} ≥ 하한 ${f(t.sqi_min)}` };
  const anomaly = hold_reason === 'rppg_anomaly';
  const conditions = anomaly
    ? [
        quality,
        { met: p_model < t.main_fake_min, title: '메인 모델은 진짜 쪽으로 봤습니다', detail: `P_model ${f(p_model)} < 판정선 ${f(t.main_fake_min)}` },
        { met: p_rppg >= t.rppg_tau, title: 'rPPG가 이상 신호를 보였습니다', detail: `P_rppg ${f(p_rppg)} ≥ 이상 신호 기준 τ ${f(t.rppg_tau)}` },
      ]
    : [
        quality,
        { met: p_model >= t.main_fake_min, title: '메인 모델은 가짜 쪽으로 봤습니다', detail: `P_model ${f(p_model)} ≥ 판정선 ${f(t.main_fake_min)}` },
        {
          met: axis_gap >= t.conflict_gap,
          title: '두 축의 판단이 크게 다릅니다',
          detail: `|${f(p_model)} − ${f(p_rppg)}| = ${f(axis_gap)} ≥ 상충 임계 ${f(t.conflict_gap)}`,
        },
      ];

  return (
    <section className="card stack">
      <h2 className="section-title">판단을 보류한 이유 — {HOLD_REASON_META[hold_reason].label}</h2>
      <p className="lead">아래 조건이 모두 성립해 판정을 내리지 않고 사람의 검토로 넘겼습니다.</p>
      <ol className="hold-conditions">
        {conditions.map((condition) => (
          <li key={condition.title}>
            <span className="hold-conditions__mark" role="img" aria-label={condition.met ? '성립' : '불성립'}>
              {condition.met ? '✓' : '×'}
            </span>
            <span>
              <strong>{condition.title}</strong>
              <span className="hold-conditions__detail">{condition.detail}</span>
            </span>
          </li>
        ))}
      </ol>
      <p className="formula">
        {anomaly ? '보류 조건: SQI ≥ 하한 AND P_model < 판정선 AND P_rppg ≥ τ' : '보류 조건: SQI ≥ 하한 AND P_model ≥ 판정선 AND |P_model − P_rppg| ≥ 상충 임계'}
      </p>
      <p className="caption">
        {anomaly
          ? '메인 모델이 놓쳤을 수 있는 합성 영상입니다. rPPG는 판정을 \'진짜\'로 바꾸지 않고, 의심스러울 때만 검토로 넘깁니다.'
          : '진짜 영상을 가짜로 단정하지 않도록, 믿을 만한 두 근거가 서로 반대를 가리키면 검토로 넘깁니다.'}
      </p>
    </section>
  );
}
