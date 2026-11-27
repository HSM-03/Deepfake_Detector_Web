import type { HoldReason, JobListItem, Review, ReviewState, VerdictKind } from '@/types/api';

/**
 * 판정 표기 규격 (화면설계서 1장 공통 규격).
 * 색만으로 구분하지 않도록 아이콘(기호)과 텍스트를 항상 같이 쓴다.
 */
export const VERDICT_META: Record<VerdictKind, { symbol: string; label: string }> = {
  real: { symbol: '□', label: '진짜' },
  fake: { symbol: '■', label: '가짜' },
  hold: { symbol: '◆', label: '판단 보류' },
  failed: { symbol: '×', label: '분석 불가' },
  running: { symbol: '◐', label: '진행 중' },
  canceled: { symbol: '–', label: '취소됨' },
};

/** 판단 보류 건의 검토 상태 표기. 판정 카드, 검토 칸, 이력 상태 열·필터가 모두 이 이름을 쓴다 */
export const REVIEW_STATE_META: Record<Exclude<ReviewState, 'none'>, { symbol: string; label: string }> = {
  pending: { symbol: '◆', label: '검토 대기' },
  needs_more_review: { symbol: '◆', label: '추가 검토 필요' },
  reviewed: { symbol: '✓', label: '검토 완료' },
};

/** 검토 기록 → 검토 상태. 기록이 없으면 검토 대기, '추가 검토 필요'면 그대로, 진짜·가짜로 정했으면 검토 완료 */
export function reviewStateOf(review: Pick<Review, 'decision'> | null): Exclude<ReviewState, 'none'> {
  if (!review) return 'pending';
  return review.decision === 'needs_more_review' ? 'needs_more_review' : 'reviewed';
}

/** 0~1 점수가 기준선의 어느 쪽인지: P_model은 메인 모델 판정선(main_fake_min), P_rppg는 이상 신호 기준(rppg_tau) */
export type ScoreZone = 'real' | 'fake';

export function scoreZone(value: number, line: number): ScoreZone {
  return value >= line ? 'fake' : 'real';
}

/** 판단 보류 이유 표기 */
export const HOLD_REASON_META: Record<HoldReason, { label: string; summary: string }> = {
  conflict: { label: '두 축 상충', summary: '메인 모델은 가짜 쪽인데 rPPG는 정상 맥박에 가깝게 봤습니다' },
  rppg_anomaly: { label: 'rPPG 이상 신호', summary: '메인 모델은 진짜 쪽인데 rPPG가 이상 신호를 보였습니다' },
};

/** 이력 행 → 판정 표시 종류 */
export function verdictKindOf(item: Pick<JobListItem, 'verdict' | 'state'>): VerdictKind {
  if (item.verdict) return item.verdict;
  if (item.state === 'failed') return 'failed';
  if (item.state === 'canceled') return 'canceled';
  return 'running';
}
