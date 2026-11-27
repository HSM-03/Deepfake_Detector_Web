"""
판정 규칙 — rPPG 비대칭 규칙 (docs/rppg-region-preregistration.md 3절, 14주차 최종 버전)

  메인 모델 판정: P_model ≥ MAIN_FAKE_MIN → 가짜, 그 아래 → 진짜
  rPPG는 어떤 경우에도 '진짜' 판정을 만들지 않는다. SQI ≥ 하한일 때만 판정을 '판단 보류'로 올린다:
    - 메인 진짜 + P_rppg ≥ τ                      → 판단 보류 (hold_reason = 'rppg_anomaly', rPPG 이상 신호)
    - 메인 가짜 + |P_model − P_rppg| ≥ 상충 임계   → 판단 보류 (hold_reason = 'conflict', 두 축 상충)
  SQI < 하한 → 'rPPG 미반영' 표시, 판정은 메인 모델 그대로
  S = (1 − w)·P_model + w·P_rppg (w = α·SQI)는 판정에 쓰지 않는 표시용 참고 점수다(상세제안서 대비 설계 변경).

임계값은 모두 settings.py에 있다. 판정에 쓴 임계값은 결과와 함께 저장한다(thresholds()).
"""
from dataclasses import dataclass

from . import settings


@dataclass
class FusionOutcome:
    verdict: str  # 'real' | 'fake' | 'hold'
    main_verdict: str  # 메인 모델만의 판정 'real' | 'fake'
    hold_reason: str | None  # 'conflict' | 'rppg_anomaly' (보류가 아니면 None)
    score: float  # S — 표시용 참고 점수(판정에 쓰지 않음)
    w: float
    axis_gap: float
    rppg_low_contribution: bool
    sqi_grade: str  # 'good' | 'fair' | 'poor'


def thresholds() -> dict:
    """API 응답의 Thresholds 형식 (frontend/src/types/api.ts)"""
    return {
        'main_fake_min': settings.MAIN_FAKE_MIN,
        'rppg_tau': settings.RPPG_TAU,
        'conflict_gap': settings.CONFLICT_GAP,
        'sqi_min': settings.SQI_MIN,
        'alpha': settings.ALPHA,
    }


def sqi_grade(sqi: float) -> str:
    if sqi >= settings.SQI_GOOD_MIN:
        return 'good'
    if sqi >= settings.SQI_MIN:
        return 'fair'
    return 'poor'


def fuse(p_model: float, p_rppg: float, sqi: float) -> FusionOutcome:
    w = settings.ALPHA * sqi
    gap = abs(p_model - p_rppg)
    main = 'fake' if p_model >= settings.MAIN_FAKE_MIN else 'real'
    reliable = sqi >= settings.SQI_MIN

    reason = None
    if reliable and main == 'real' and p_rppg >= settings.RPPG_TAU:
        reason = 'rppg_anomaly'  # 메인 모델이 놓쳤을 수 있는 가짜를 사람 검토로 넘긴다
    elif reliable and main == 'fake' and gap >= settings.CONFLICT_GAP:
        reason = 'conflict'  # 진짜 영상을 가짜로 단정하지 않고 사람 검토로 넘긴다

    return FusionOutcome(
        verdict='hold' if reason else main,
        main_verdict=main,
        hold_reason=reason,
        score=round((1 - w) * p_model + w * p_rppg, 3),
        w=round(w, 3),
        axis_gap=round(gap, 3),
        rppg_low_contribution=not reliable,
        sqi_grade=sqi_grade(sqi),
    )
