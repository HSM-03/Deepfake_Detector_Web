<div align="center">

# 딥페이크 탐지기

### rPPG 생체신호 교차검증 기반 영상 진위 판별 시스템

영상 속 얼굴의 **합성 흔적**과 피부에 비치는 **맥박 신호**를 함께 분석해<br>
**진짜 / 가짜 / 판단 보류**로 판정하고, 그 근거를 웹 대시보드로 보여 줍니다.

![React](https://img.shields.io/badge/React_18-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-37814A?style=flat-square&logo=celery&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

2026년도 심화응용프로젝트 · 인하공업전문대학 컴퓨터시스템공학과 (지능·응용 S/W 분야)

<img src="docs/images/scr07_hold.png" alt="판단 보류 결과 화면" width="88%">

<sub>판단 보류 결과 화면 — 메인 모델은 진짜 쪽이지만 신호 품질이 충분한 맥박 신호가 이상해 사람의 검토로 넘긴 경우 (화면 속 수치는 예시 데이터)</sub>

</div>

---

## 목차

- [핵심 아이디어](#핵심-아이디어)
- [주요 기능](#주요-기능)
- [시스템 구조](#시스템-구조)
- [판정 규칙](#판정-규칙--rppg는-진짜를-만들지-않는다)
- [화면](#화면)
- [실험 설계](#실험-설계--결과를-보기-전에-규칙을-정했다)
- [주요 결과](#주요-결과)
- [한계와 후속 과제](#한계와-후속-과제)
- [실행 방법](#실행-방법)
- [저장소 구조](#저장소-구조)
- [데이터·모델·라이선스](#데이터모델라이선스)

---

## 핵심 아이디어

진짜 사람의 얼굴은 심장이 뛸 때마다 피부색이 **아주 미세하게** 바뀝니다. 눈에는 보이지 않지만 카메라 영상에는 남습니다.
이 신호를 영상에서 읽어 내는 기술이 **rPPG**(remote photoplethysmography, 원격 광혈류 측정)입니다.
합성된 얼굴에서는 이 맥박이 약해지거나, 얼굴 부위마다 어긋날 수 있습니다.

| 판별 축 | 보는 것 | 점수 |
|---|---|---|
| **메인 모델** | 얼굴 이미지의 합성 흔적 (DeepfakeBench EfficientNet-B4) | `P_model` |
| **rPPG** | 얼굴 피부에서 읽은 맥박 신호가 실제 사람처럼 일관된지 | `P_rppg` |
| **신호 품질** | 맥박 신호를 믿을 수 있는지 (얼굴 크기·압축·조명·움직임) | `SQI` |

원리가 **서로 다른 두 근거**로 교차검증하고, 둘이 엇갈리면 억지로 한쪽을 고르지 않고 **판단 보류**로 사람에게 넘깁니다.

## 주요 기능

- 🎞️ **영상 업로드·검증**: 손상 파일 확인, 10초 미만 영상 거절
- 🧠 **메인 모델 판별**: 32프레임에서 얼굴을 정렬해 가짜 확률을 구하고, 위아래 10%를 뺀 평균으로 `P_model` 계산
- 💓 **rPPG 신호 분석**
  - 이마·양 볼 등 피부 영역을 프레임마다 추적합니다.
  - CHROM 방식으로 맥박 신호를 만들고, 0.7~4Hz 대역통과 필터와 스펙트럼으로 심박을 구합니다.
  - 필터와 스펙트럼은 직접 구현했고 SciPy와 비교해 검증했습니다.
- 📊 **맥박 특징 6개 → `P_rppg`**: 심박 범위, 신호 대 잡음비, 스펙트럼 엔트로피, 부위 간 심박 차이, 부위 간 신호 상관, 구간별 심박 변동 → 로지스틱 회귀 분류기
- 🛡️ **신호 품질 지수(SQI)**: 네 항목 중 가장 낮은 값(가장 약한 고리). 낮으면 rPPG를 판정에 반영하지 않습니다.
- ⚖️ **비대칭 판정 규칙**: rPPG는 '진짜' 판정을 만들 수 없고, 판단 보류만 만듭니다.
- 🖥️ **웹 대시보드**
  - 화면 7개: 업로드, 진행, 결과, 근거, 판단 보류, 분석 불가, 이력
  - 맥박 파형·스펙트럼·부위별 심박을 실제 값으로 그립니다.
  - 분석은 비동기로 처리하며 진행률과 취소를 지원하고, 분석 이력을 저장합니다.

## 시스템 구조

```mermaid
flowchart LR
    subgraph Web["웹 서비스 (Docker Compose)"]
        direction LR
        FE["🖥️ 웹 대시보드<br/>React 18 · TypeScript<br/>화면 7개"]
        API["⚡ API 서버<br/>FastAPI · REST API 7개"]
        Q[("📮 작업 큐<br/>Redis")]
        W["⚙️ 분석 워커<br/>Celery"]
        DB[("🗄️ SQLite<br/>분석 이력·결과")]
        FE <--> API
        API --> Q --> W
        API <--> DB
        W --> DB
    end
```

```mermaid
flowchart LR
    U["업로드·검증<br/>10초 미만 거절"] --> P["전처리<br/>프레임 추출·얼굴 검출"]
    P --> M["메인 모델<br/>EfficientNet-B4<br/>→ P_model"]
    P --> R["rPPG 신호 분석<br/>부위 추적 → CHROM → 심박<br/>특징 6개 → P_rppg · SQI"]
    M --> F{"최종 판정<br/>비대칭 규칙"}
    R --> F
    F --> O["결과·근거<br/>진짜 / 가짜 / 판단 보류"]
    style M fill:#e8f0fe,stroke:#2563eb
    style R fill:#e7f6ec,stroke:#16a34a
    style F fill:#fff4e5,stroke:#ea7317
```

영상 1편에 노트북 CPU(Intel Core Ultra 5 228V, GPU 없음)로 약 **30~60초**가 걸립니다(메인 모델 25~35초 + rPPG 3~17초).

## 판정 규칙 — "rPPG는 '진짜'를 만들지 않는다"

맥박 신호는 영상 품질에 크게 흔들립니다. 그래서 rPPG가 가짜를 진짜로 바꿔 주는 일은 **구조적으로 막고**, 의심을 키우는 방향으로만 쓰게 했습니다.

```mermaid
flowchart TD
    A["P_model ≥ 0.7 ?"] -->|예| FK["가짜"]
    A -->|아니오| RL["진짜"]
    FK --> S1{"SQI ≥ 0.5 이고<br/>|P_model − P_rppg| ≥ 0.4 ?"}
    RL --> S2{"SQI ≥ 0.5 이고<br/>P_rppg ≥ τ (0.5462) ?"}
    S1 -->|예| H1["◆ 판단 보류<br/>두 축 상충"]
    S1 -->|아니오| F1["■ 가짜"]
    S2 -->|예| H2["◆ 판단 보류<br/>rPPG 이상 신호"]
    S2 -->|아니오| R1["● 진짜"]
    style H1 fill:#fff4e5,stroke:#ea7317
    style H2 fill:#fff4e5,stroke:#ea7317
    style F1 fill:#fde8e8,stroke:#dc2626
    style R1 fill:#e7f6ec,stroke:#16a34a
```

- SQI가 0.5보다 낮으면 "rPPG 미반영(신호 품질 낮음)"으로 표시하고 메인 판정을 따릅니다.
- 판단 보류는 "사람이 한 번 더 확인하라"는 표시입니다.
- 두 점수의 가중 평균 `S = (1 − w)·P_model + w·P_rppg` (w = 0.5·SQI)는 **화면에 참고값으로만** 보여 주고 판정에는 쓰지 않습니다. 상세제안서에서는 S로 판정하려 했지만, 실험 결과를 보고 설계를 바꿨습니다.
- 임계값은 모두 [`backend/analysis/settings.py`](backend/analysis/settings.py) 한 곳에 있습니다.

## 화면

<table>
  <tr>
    <td width="50%"><img src="docs/images/scr01_upload.png" alt="영상 업로드"><br><b>SCR-01 영상 업로드</b> — 끌어다 놓고 분석 시작</td>
    <td width="50%"><img src="docs/images/scr02_progress.png" alt="분석 진행 상태"><br><b>SCR-02 분석 진행 상태</b> — 5단계 진행, 진행률, 단계 로그</td>
  </tr>
  <tr>
    <td><img src="docs/images/scr03_result.png" alt="분석 결과 요약"><br><b>SCR-03 분석 결과 요약</b> — 최종 판정, 두 점수, SQI</td>
    <td><img src="docs/images/scr04_evidence.png" alt="판정 근거 상세"><br><b>SCR-04 판정 근거 상세</b> — 맥박 파형·스펙트럼, 특징 6개</td>
  </tr>
  <tr>
    <td><img src="docs/images/scr05_history.png" alt="분석 이력"><br><b>SCR-05 분석 이력</b> — 검색·필터, 이력 표, 삭제</td>
    <td><img src="docs/images/scr06_failed.png" alt="분석 불가 안내"><br><b>SCR-06 분석 불가 안내</b> — 중단 사유 수치와 해결 방법</td>
  </tr>
</table>

<sub>실제 구현한 화면이며, 화면 속 파일명과 수치는 화면 확인용 예시 데이터입니다. 데이터셋 인물의 얼굴은 초상권과 이용 약관에 따라 싣지 않습니다.</sub>

## 실험 설계 — "결과를 보기 전에 규칙을 정했다"

평가 기준, 데이터 분할, 계속·중단 판단 규칙을 **결과를 보기 전에 문서로 정해 두고**(사전 등록) 그대로 따랐습니다.
최종 시험은 버전을 고정한 뒤 **딱 한 번만** 열었습니다. 결과를 본 뒤 설정을 바꾸지 않았습니다.
→ [`docs/rppg-region-preregistration.md`](docs/rppg-region-preregistration.md)

| 구분 | 데이터 | 용도 |
|---|---|---|
| ① 학습 | FaceForensics++ c0 · Deepfakes 118쌍 + FaceSwap 114쌍 | rPPG 분류기 학습 |
| ② 개발 검증 | FaceForensics++ c0 · Deepfakes·FaceShifter·Face2Face·NeuralTextures 각 95~96쌍 | 개발 중 판단·설정 결정 |
| ③ rPPG 최종 시험 🔒 | FaceForensics++ c0 · **새 100쌍** × 학습 때 안 본 조작 방식 3가지 | 고정 뒤 1번만. 영상 400개의 지문(sha256)을 평가 전에 커밋 |
| ④ 시스템 최종 평가 🔒 | **Celeb-DF 평가 목록 518편** + 팀원 직접 촬영 8편 | 고정 뒤 1번만 |

- **서비스 목표**: 공유하기 전에 의심 영상을 거르는 1차 검사입니다.
  - 진짜 오판율(진짜 → 가짜·보류)을 **10% 이하**로 지키면서 가짜 놓침률(가짜 → 진짜)을 최소로 합니다.
  - 판단 보류는 20% 이하로 둡니다.
- **통계**: AUC는 쌍 단위 부트스트랩 2,000회, 비율은 Wilson 95% 신뢰구간입니다.
- FaceForensics++는 메인 모델의 학습 데이터라서 메인 모델 평가에는 쓰지 않았습니다.

## 주요 결과

### 1. 압축이 적은 영상에서는 rPPG가 처음 보는 조작도 구분한다 (③)

<img src="docs/figures/final_test_auc.png" alt="③ rPPG 최종 시험 AUC" width="85%">

- 서비스 rPPG 분류기는 학습 때 보지 못한 **FaceShifter 0.77, Face2Face 0.75**의 AUC를 냈습니다.
  - 예전(5단계) 모델은 같은 방식에서 0.22, 0.14로 거꾸로 판단했습니다. 학습 데이터를 두 조작 방식으로 늘린 것이 결정적이었습니다.
- 얼굴 **안쪽–바깥쪽 맥박을 비교하는 특징**을 더하면 **0.84, 0.83**으로 올랐습니다. 기존 대비 차이의 신뢰구간 하한도 0보다 컸습니다(+0.072, +0.075).
  - 개발 검증(②)에서는 사전 등록 기준을 아슬아슬하게 넘지 못해 서비스에는 넣지 않았습니다. 후속 과제입니다.
- 입 주변만 바꾸는 NeuralTextures는 모든 모델이 0.5 아래였습니다. rPPG로는 구분하지 못합니다.

### 2. 압축된 인터넷 영상에서는 맥박 신호가 무너진다

<img src="docs/figures/rppg_compression.png" alt="압축 정도에 따른 심박 오차와 구분력" width="85%">

- 정답 심박이 있는 UBFC-rPPG(3명, 20초 조각 9개)에서 원본 영상의 심박 오차는 **1.57 BPM**(MAE, 서비스와 같은 얼굴 피부 영역)입니다.
- 같은 영상을 다시 압축하면 오차가 급격히 커지고, Celeb-DF는 신호가 **무너지기 시작하는 구간**(픽셀당 약 0.077비트)에 있습니다.

### 3. 시스템 최종 평가 — 안전 조건은 지켰지만 가짜를 절반 놓친다 (④)

<img src="docs/figures/final_eval_tradeoff.png" alt="판정선에 따른 두 오류의 맞바꿈" width="85%">

Celeb-DF 평가 목록 518편 중 10초 이상인 **455편**(진짜 161, 가짜 294). 10초 미만 63편은 서비스가 거절하는 영상이라 분석 불가로 셌습니다.

| 판정선 0.7 | 진짜 오판 | 가짜 놓침 | 판단 보류 |
|---|---|---|---|
| 메인 모델 단독 | 7.4% (12/161) | 54.4% (160/294) | 0% |
| **최종 규칙 (메인 + rPPG)** | **8.1%** (13/161) | **54.4%** (160/294) | 1.3% (6/455) |

- **안전 조건은 모두 지켰습니다**: 진짜 오판 ≤ 10%, 보류 ≤ 20%, rPPG가 '진짜'를 만들지 않음.
- 하지만 신호 품질이 충분한(SQI ≥ 0.5) 영상이 **455편 중 45편(10%)뿐**이었습니다. 그래서 **rPPG가 새로 걸러 낸 가짜는 0편**입니다.
  - Celeb-DF에서 P_rppg의 AUC는 0.47로 무작위 수준이었습니다(신호 품질이 충분한 영상만 보면 0.33). P_model은 0.82였습니다.
- 진짜 오판 10% 이하를 지키는 판정선은 0.7뿐이었습니다. 이 조건에서는 가짜를 절반 넘게 놓치고, 메인 모델 단독도 같으므로 메인 모델의 한계입니다.

**팀원 직접 촬영 영상 8편 (모두 진짜)**

| 촬영 | P_model (가만히 / 말하기) | 최종 판정 | 형식 |
|---|---|---|---|
| 팀원 A · 휴대폰 | 0.21 / 0.28 | 진짜 / 진짜 | HEVC, 1080×1920, 30fps |
| 팀원 A · 웹캠 | 0.88 / 0.92 | 가짜 / 가짜 | H.264, 1920×1080, 30fps |
| 팀원 B · 휴대폰 | 0.95 / 0.90 | 가짜 / 가짜 | H.264, 1080×1920, 가변 38~60fps |
| 팀원 B · 웹캠 | 0.93 / 0.78 | 보류 / 가짜 | H.264, 1280×720, 30fps |

- 메인 모델이 진짜 8편 중 6편을 가짜로 봤습니다.
- 원본 비트레이트가 8~27 Mbps라 압축 때문은 아닙니다. 학습 데이터(압축된 인터넷 영상)와 요즘 카메라의 고화질·자체 보정 영상 사이의 **도메인 차이**로 보입니다.
- rPPG는 그중 1편을 가짜 → 판단 보류로 바꿨습니다(두 축 상충).

### 결론

> **rPPG 교차검증은 압축이 적고 얼굴이 잘 보이는 영상에서는 학습 때 보지 못한 조작 방식도 구분하지만, 압축된 인터넷 영상에서는 신호 품질이 낮아 거의 쓰이지 못한다.**
> 이 프로젝트는 rPPG 교차검증이 **언제 도움이 되고 언제 도움이 되지 않는지**를 사전 등록한 실험으로 수치화했습니다.

단계별 상세 기록은 [`docs/backend-plan.md`](docs/backend-plan.md)에 있습니다.

## 한계와 후속 과제

| 한계 | 후속 과제 |
|---|---|
| 압축 영상에서 맥박 신호 품질이 낮음 (Celeb-DF SQI ≥ 0.5는 10%) | 압축에 강한 딥러닝 기반 rPPG 추출 |
| 부위 간 비교 특징은 ③에서 효과를 보였지만 서비스에 반영하지 않음 | 서비스 반영과 새 데이터로 재검증 |
| 입 주변만 바꾸는 조작(NeuralTextures)은 rPPG로 구분 불가 | 입·턱 주변 부위 신호 활용 |
| 메인 모델이 다른 카메라·화질의 진짜 영상을 가짜로 보는 경향 | 다양한 카메라 영상으로 보완·보정 |
| 직접 촬영 영상 2명 8편, 10초 미만 영상 분석 불가 | 표본 확대, 짧은 영상 처리 |

## 실행 방법

처음이라면 [`docs/SETUP.md`](docs/SETUP.md)의 순서를 따라 주세요.

**프론트엔드만 (목 API — 백엔드 없이 화면 확인)**

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

**전체 시스템 (WSL2 Ubuntu의 Docker, 저장소 루트에서)**

```bash
docker compose up --build    # Redis + API 서버 + 분석 워커
```

- API 문서: http://localhost:8000/docs · 상태 확인: http://localhost:8000/api/health
- 프론트엔드를 실제 백엔드에 붙이려면 `frontend/.env.development.local`에 `VITE_USE_MOCK=false`를 적고 `npm run dev`를 다시 시작합니다.
- 모델 가중치와 데이터셋은 저장소에 없습니다.
  - 기본 경로는 `D:\Deepfake_Models`, `D:\Deepfake_Datasets`입니다.
  - 다른 경로를 쓰려면 저장소 루트 `.env`에 `MODEL_HOST_DIR`, `DATASET_HOST_DIR`를 적습니다.
- 모델 없이 화면만 확인하려면 `USE_DUMMY_MAIN_MODEL=true`, `USE_DUMMY_RPPG=true`로 더미 모드를 켭니다.

**웹 없이 실행하는 분석 스크립트** (컨테이너 안에서 `python -m scripts.<이름>`)

| 스크립트 | 하는 일 |
|---|---|
| `run_main_model` | 메인 모델 단독 실행 (얼굴 검출률·실패 원인 함께 출력) |
| `check_dsp` | 직접 구현한 필터·스펙트럼을 SciPy와 비교 |
| `run_rppg` | UBFC 정답 대비 심박 오차 / 일반 영상의 SNR·부위 간 차이 |
| `region_task3` · `region_final_test` | 부위 간 비교 특징 평가 (개발 검증 / 최종 시험) |
| `final_eval` | 시스템 최종 평가 (`run` → `report`) |
| `plot_rppg_compression` · `plot_final_results` | README·보고서 그림 생성 |

## 저장소 구조

```
frontend/                React 18 + Vite + TypeScript 대시보드 (목 API 내장)
  src/types/api.ts       API 형식의 기준
backend/
  app/                   FastAPI(API 7개) + Celery 워커 + SQLite·Redis
  analysis/              분석 파이프라인 — 메인 모델, 얼굴 정렬, rPPG, SQI, 판정. 설정은 settings.py 한 곳
  rppg_region/           얼굴 부위별 맥박 신호와 부위 간 비교 특징 (연구용, 서비스 미사용)
  scripts/               웹 없이 실행하는 분석·평가·그림 스크립트
docs/
  rppg-region-preregistration.md   사전 등록 (평가 규칙과 변경 기록)
  backend-plan.md        단계별 진행 계획과 결과
  screen-spec.md         화면설계서 요약 (화면·API 기준)
  SETUP.md               새 PC 개발 환경 준비
  figures/ · images/     결과 그림 · 화면 캡처
docker-compose.yml       Redis + API 서버 + 분석 워커
```

## 기술 스택

| 영역 | 사용 기술 |
|---|---|
| 프론트엔드 | React 18, TypeScript, Vite, Axios, Recharts, MSW(목 API) |
| 백엔드 | Python 3.10, FastAPI 0.115, Celery 5.4, Redis 7, SQLite(SQLAlchemy) |
| 분석 | PyTorch 2.5(CPU), efficientnet_pytorch, OpenCV 4.10, dlib 19.24, MediaPipe 0.10, NumPy, SciPy, scikit-learn 1.6 |
| 실행 환경 | Docker Compose, WSL2 Ubuntu |

## 데이터·모델·라이선스

- **Celeb-DF v2**: 판정선 결정(평가 목록 밖 검증 세트)과 최종 평가에 씁니다. `List_of_testing_videos.txt`의 518편은 최종 평가에만 썼습니다.
- **FaceForensics++**: rPPG 특징 분석과 rPPG 분류기 학습·시험에만 씁니다. 메인 모델의 학습 데이터라서 메인 모델 평가에는 쓰지 않습니다.
- **UBFC-rPPG**(Bobbia et al., 2017): 정답 심박이 있어 rPPG 정확도 확인에만 씁니다.
- 데이터셋은 각 이용 약관에 따라 저장소에 포함하지 않으며, 데이터셋 인물의 얼굴 이미지도 올리지 않습니다.
- 메인 모델 가중치와 얼굴 정렬 방식은 [DeepfakeBench](https://github.com/SCLBD/DeepfakeBench)(© 2023 CUHK(SZ), CC BY-NC 4.0)를 따릅니다.
  - `backend/analysis/face_align.py`는 DeepfakeBench 전처리를 옮긴 코드입니다(출처는 파일 머리말에 표기).
  - 가중치 파일은 저장소에 포함하지 않습니다.
- 학습 목적의 비상업적 프로젝트입니다.
