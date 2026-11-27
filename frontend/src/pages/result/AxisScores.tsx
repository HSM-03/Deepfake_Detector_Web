import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Customized,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AXIS_TICK, GRID_STROKE, THRESHOLD_STROKE, TOOLTIP_STYLE, ZONE_STYLE } from '@/lib/chartStyle';
import { formatScore } from '@/lib/format';
import { TERMS } from '@/lib/terms';
import { scoreZone, type ScoreZone } from '@/lib/verdict';
import type { DoneResult } from '@/types/api';

interface Props {
  /** 점수가 산출된 결과의 공통 필드 (SCR-03·07) */
  result: Pick<DoneResult, 'p_model' | 'p_rppg' | 'thresholds' | 'sqi'> & { p_rppg_provisional?: boolean };
  /** 참고 종합 점수 S. 판단 보류 건은 null(표시하지 않음) */
  score: number | null;
  /** 두 막대 사이 차이를 화살표로 이어 상충 정도를 보여 준다 (SCR-07) */
  gapArrow?: boolean;
}

interface Axis {
  /** 쉬운 말 이름 (예: 영상 조작 흔적) */
  name: string;
  /** 기술 용어 (예: P_model) */
  term: string;
  value: number;
  zone: ScoreZone;
  /** 기준선 대비 위치 이름 (예: 판정선 미만) */
  zoneLabel: string;
  /** 위치 대신 보여 줄 짧은 설명 (예: P_rppg가 임시 값일 때) */
  note?: string;
}

/** Y축 눈금: '이름 점수' + '용어 · 위치' 두 줄. 점수를 막대 끝에 두면 S 실선과 겹쳐서 여기에 적는다 */
function AxisTick({ x, y, axis }: { x: number; y: number; axis: Axis }) {
  return (
    <text x={x} y={y} textAnchor="end" fontSize={13.5}>
      <tspan x={x} dy="-0.2em" fontWeight={700} fill="var(--color-text)">
        {axis.name} {formatScore(axis.value)}
      </tspan>
      <tspan x={x} dy="1.45em" fontSize={12} fill="var(--color-text-muted)">
        {axis.term} · {axis.note ?? axis.zoneLabel}
      </tspan>
    </text>
  );
}

/** Recharts가 Customized에 넘겨 주는 차트 좌표 정보 중 쓰는 것만 */
interface ChartGeometry {
  xAxisMap?: Record<string, { scale: (value: number) => number }>;
  offset?: { top: number; height: number };
}

/** 두 막대 사이(세로 가운데)에 그리는 양방향 화살표 */
function GapArrow({ xAxisMap, offset, from, to, label }: ChartGeometry & { from: number; to: number; label: string }) {
  const scale = xAxisMap && Object.values(xAxisMap)[0]?.scale;
  if (!scale || !offset) return null;
  const x1 = scale(Math.min(from, to));
  const x2 = scale(Math.max(from, to));
  const y = offset.top + offset.height / 2;
  const head = 7;
  return (
    <g fill="var(--color-text)">
      <line x1={x1 + head} y1={y} x2={x2 - head} y2={y} stroke="var(--color-text)" strokeWidth={2} />
      <polygon points={`${x1},${y} ${x1 + head},${y - 4} ${x1 + head},${y + 4}`} />
      <polygon points={`${x2},${y} ${x2 - head},${y - 4} ${x2 - head},${y + 4}`} />
      <text x={(x1 + x2) / 2} y={y - 8} textAnchor="middle" fontSize={12.5} fontWeight={700}>
        {label}
      </text>
    </g>
  );
}

/**
 * SCR-03 ② 두 판별 축 점수 — P_model·P_rppg를 같은 0~1 막대로 나열한다.
 * P_model은 메인 모델 판정선, P_rppg는 rPPG 이상 신호 기준 τ와 비교해 색을 칠하고, 지금 적용된 보류 규칙을 아래에 적는다. SCR-07에서도 쓴다.
 */
export function AxisScores({ result, score, gapArrow = false }: Props) {
  const { p_model, p_rppg, sqi, thresholds: t } = result;
  const f = formatScore;
  const gap = Math.abs(p_model - p_rppg);
  const mainFake = p_model >= t.main_fake_min;
  const reliable = sqi.value >= t.sqi_min;
  const modelZone = scoreZone(p_model, t.main_fake_min);
  const rppgZone = scoreZone(p_rppg, t.rppg_tau);

  const axes: Axis[] = [
    {
      name: TERMS.pModel.label,
      term: TERMS.pModel.term,
      value: p_model,
      zone: modelZone,
      zoneLabel: mainFake ? '판정선 이상 · 가짜 쪽' : '판정선 미만 · 진짜 쪽',
    },
    {
      name: TERMS.pRppg.label,
      term: TERMS.pRppg.term,
      value: p_rppg,
      zone: rppgZone,
      zoneLabel: rppgZone === 'fake' ? 'τ 이상 · 이상 신호' : 'τ 미만 · 이상 신호 아님',
      note: result.p_rppg_provisional ? '임시: 메인 모델 값' : undefined,
    },
  ];
  const summary = axes.map((axis) => `${axis.name} ${f(axis.value)} ${axis.zoneLabel}`).join(', ');

  // 지금 적용된 규칙 (rPPG는 '진짜' 판정을 만들지 않고 보류로만 올린다)
  let rule: { warn: boolean; title: string; detail: string };
  if (!reliable) {
    rule = { warn: false, title: 'rPPG 미반영 — 메인 모델 판정을 따릅니다.', detail: `SQI ${f(sqi.value)} < 하한 ${f(t.sqi_min)}` };
  } else if (mainFake) {
    const conflict = gap >= t.conflict_gap;
    rule = {
      warn: conflict,
      title: conflict ? '메인 모델은 가짜 쪽인데 rPPG는 정상에 가까워 두 축이 상충합니다.' : '두 축의 판단이 상충하지 않습니다.',
      detail: `축 간 차이 |P_model − P_rppg| = ${f(gap)} ${conflict ? '≥' : '<'} 상충 임계 ${f(t.conflict_gap)}`,
    };
  } else {
    const anomaly = p_rppg >= t.rppg_tau;
    rule = {
      warn: anomaly,
      title: anomaly ? '메인 모델은 진짜 쪽인데 rPPG가 이상 신호를 보였습니다.' : 'rPPG에서도 이상 신호가 보이지 않습니다.',
      detail: `P_rppg ${f(p_rppg)} ${anomaly ? '≥' : '<'} 이상 신호 기준 τ ${f(t.rppg_tau)}`,
    };
  }

  return (
    <section className="card stack">
      <h2 className="section-title">두 판별 축은 이렇게 봤습니다</h2>
      <p className="lead">두 축을 같은 0~1 눈금에 놓았습니다. 오른쪽으로 갈수록 조작 가능성이 큽니다.</p>

      <div role="img" aria-label={`두 축 점수 막대 차트: ${summary}`}>
        {/* 화살표와 글자가 들어갈 자리가 필요해 상충 표시 때는 막대 사이를 넓힌다 */}
        <ResponsiveContainer width="100%" height={gapArrow ? 196 : 160}>
          <BarChart data={axes} layout="vertical" margin={{ top: 24, right: 24, bottom: 0, left: 8 }}>
            <CartesianGrid horizontal={false} stroke={GRID_STROKE} />
            <XAxis
              type="number"
              domain={[0, 1]}
              ticks={[0, 0.2, 0.4, 0.6, 0.8, 1]}
              tickFormatter={(v: number) => v.toFixed(1)}
              tick={AXIS_TICK}
              stroke={GRID_STROKE}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={196}
              tick={({ x, y, index }: { x: number; y: number; index: number }) => (
                <AxisTick x={x} y={y} axis={axes[index]} />
              )}
              axisLine={false}
              tickLine={false}
            />
            <ReferenceLine x={t.main_fake_min} stroke={THRESHOLD_STROKE} strokeDasharray="4 4"
              label={{ value: '판정선', position: 'insideBottomRight', fontSize: 11.5, fill: 'var(--color-text-muted)' }} />
            <ReferenceLine x={t.rppg_tau} stroke={THRESHOLD_STROKE} strokeDasharray="1 3"
              label={{ value: 'τ', position: 'insideBottomLeft', fontSize: 11.5, fill: 'var(--color-text-muted)' }} />
            <Tooltip
              {...TOOLTIP_STYLE}
              cursor={{ fill: 'var(--color-surface-sunken)' }}
              formatter={(v: number) => [f(v), '점수']}
            />
            <Bar dataKey="value" barSize={20} radius={[0, 4, 4, 0]} isAnimationActive={false}>
              {axes.map((axis) => (
                <Cell key={axis.term} fill={ZONE_STYLE[axis.zone].color} />
              ))}
            </Bar>
            {score !== null && (
              <ReferenceLine
                x={score}
                stroke="var(--color-text)"
                strokeWidth={2}
                label={{ value: `S(참고) ${f(score)}`, position: 'top', fontSize: 12.5, fontWeight: 700, fill: 'var(--color-text)' }}
              />
            )}
            {gapArrow && (
              <Customized
                component={(geometry: ChartGeometry) => (
                  <GapArrow {...geometry} from={p_model} to={p_rppg} label={`차이 ${f(gap)}`} />
                )}
              />
            )}
          </BarChart>
        </ResponsiveContainer>
      </div>

      <ul className="chart-legend">
        {(Object.keys(ZONE_STYLE) as ScoreZone[]).map((zone) => (
          <li key={zone}>
            <span className="chart-legend__swatch" style={{ background: ZONE_STYLE[zone].color }} />
            {ZONE_STYLE[zone].label}
          </li>
        ))}
        <li>
          <span className="chart-legend__dash" />
          메인 모델 판정선 {f(t.main_fake_min)}
        </li>
        <li>
          <span className="chart-legend__dash chart-legend__dash--dotted" />
          rPPG 이상 신호 기준 τ {f(t.rppg_tau)}
        </li>
        {score !== null && (
          <li>
            <span className="chart-legend__line" />
            참고 종합 점수 S
          </li>
        )}
      </ul>

      <p className={rule.warn ? 'callout callout--warn' : 'callout callout--ok'}>
        <span className="callout__icon" aria-hidden="true">
          {rule.warn ? '△' : '✓'}
        </span>
        <span>
          <strong>{rule.title}</strong> <span className="callout__detail">{rule.detail}</span>
        </span>
      </p>
    </section>
  );
}
