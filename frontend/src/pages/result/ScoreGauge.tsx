import { formatScore } from '@/lib/format';

interface Props {
  /** 메인 모델 점수 P_model */
  value: number;
  /** 메인 모델 판정선 (이 값 이상이면 가짜) */
  line: number;
}

/** 0~1 눈금 위에 진짜·가짜 구간(메인 모델 판정선 기준)과 메인 모델 점수의 위치를 보여 주는 게이지 (판정 카드용) */
export function ScoreGauge({ value, line }: Props) {
  const percent = (n: number) => `${n * 100}%`;
  const zones = [
    { key: 'real', label: '진짜', width: line },
    { key: 'fake', label: '가짜', width: 1 - line },
  ];

  return (
    <div
      className="score-gauge"
      role="meter"
      aria-label="메인 모델 점수 P_model"
      aria-valuemin={0}
      aria-valuemax={1}
      aria-valuenow={value}
      aria-valuetext={`${formatScore(value)}, 판정선 ${formatScore(line)}`}
    >
      <div className="score-gauge__track">
        {zones.map((zone) => (
          <div key={zone.key} className={`score-gauge__zone score-gauge__zone--${zone.key}`} style={{ flexGrow: zone.width }}>
            <span>{zone.label}</span>
          </div>
        ))}
        <div className="score-gauge__needle" style={{ left: percent(value) }} />
      </div>
      <div className="score-gauge__ticks" aria-hidden="true">
        <span style={{ left: 0 }}>0</span>
        <span style={{ left: percent(line) }}>{formatScore(line)}</span>
        <span style={{ left: '100%' }}>1</span>
      </div>
    </div>
  );
}
