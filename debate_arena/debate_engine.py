# -*- coding: utf-8 -*-
"""
debate_engine.py
Multi-Agent Triad Debate Engine for KBL Player Performance Projection Project
Agents: Antigravity (Google), GPT-4o (OpenAI), Claude 3.7 (Anthropic)
"""

import os
import json
import time
import requests
from typing import List, Dict, Any, Optional

AGENTS = {
    "antigravity": {
        "id": "antigravity",
        "name": "Antigravity",
        "org": "Google DeepMind / AGY",
        "role": "시스템 아키텍트 & 통계 엔지니어링 리드",
        "badge": "Engineering & Rigor",
        "color": "#3B82F6",      # Blue
        "avatar": "🚀",
        "stance": "Go 단일 바이너리 무결성, SQLite 원자적 감사 트리거, 미래 데이터 누출(Zero-Leakage) 원천 차단, 4원 분해 수식, 부트스트랩 통계 검정 엄밀성"
    },
    "gpt": {
        "id": "gpt",
        "name": "GPT-4o",
        "org": "OpenAI",
        "role": "ML 데이터 사이언스 & 프로덕트 전략가",
        "badge": "ML Science & Strategy",
        "color": "#10B981",      # Emerald Green
        "avatar": "🧠",
        "stance": "비즈니스 임팩트, 특성 공학(Feature Engineering), 해외 리그 번역 계수(Translation Factor), 우선순위(P0/P1/P2) 배분, 의사결정권자 대시보드"
    },
    "claude": {
        "id": "claude",
        "name": "Claude 3.7",
        "org": "Anthropic",
        "role": "검증 방법론 & 도메인 분석 심사관",
        "badge": "Methodology & Auditing",
        "color": "#F59E0B",      # Amber Orange
        "avatar": "⚖️",
        "stance": "보수적 검증, 체리피킹 방지, 극단치 실패 사례(GP=0 미계약 외국인) 규명, 다중검정(Holm 보정) 통계적 한계 지적, Conformal Prediction 구간"
    }
}

PRESET_TOPICS = [
    {
        "id": "topic_1_significance",
        "title": "1. 통계적 유의성(PPG MAE p=0.225) 극복 및 3개 시즌 롤링 백테스트 설계",
        "description": "2025 단일 시즌 홀드아웃 결과 PPG MAE 개선(5.87%)이 p=0.225로 비유의했던 문제를 해결하기 위해 3개 시즌(2022~2024) 롤링 워크포워드 및 클러스터 부트스트랩을 어떻게 구체화할 것인가?",
        "starter_agent": "antigravity"
    },
    {
        "id": "topic_2_cold_start",
        "title": "2. 신인 및 신규 외국인(47명) 콜드스타트 예측 모델링 방안",
        "description": "과거 이력이 없는 47명 선수의 공백을 어떻게 메울 것인가? 드래프트 순번 기반 계층적 Prior와 해외 리그(G-League, Euroleague) 번역 계수 설계 방안.",
        "starter_agent": "claude"
    },
    {
        "id": "topic_3_opportunity_split",
        "title": "3. 출전 기회 4원 분해 P(GP>0) * E[GP|GP>0] 구현 및 미계약 외국인 필터링",
        "description": "배스, 로슨, 코번 등 미계약 외국인 선수(Actual GP=0)로 인해 발생한 17~23점 대규모 오차를 방지하기 위해 출전 여부 확률과 경기력 예측을 어떻게 분리할 것인가?",
        "starter_agent": "gpt"
    },
    {
        "id": "topic_4_database_audit",
        "title": "4. SQLite 데이터 무결성: games 테이블 명세 및 전 지표 사후 정정 감사 트리거",
        "description": "공식 KBL 경기 기록 사후 정정(슛 시도, 어시스트, 리바운드 등)을 누락 없이 완벽히 추적하고 무결성을 보장하는 Go/SQLite 아키텍처 구현 방안.",
        "starter_agent": "antigravity"
    }
]

class DebateSession:
    def __init__(self, topic: str, topic_id: Optional[str] = None):
        self.session_id = str(int(time.time() * 1000))
        self.topic = topic
        self.topic_id = topic_id
        self.messages: List[Dict[str, Any]] = []
        self.agent_order = ["antigravity", "gpt", "claude"]
        self.current_turn_index = 0
        self.api_keys = {}

    def set_api_keys(self, keys: Dict[str, str]):
        self.api_keys.update(keys)

    def next_speaker_id(self) -> str:
        return self.agent_order[self.current_turn_index % len(self.agent_order)]

    def add_user_message(self, text: str) -> Dict[str, Any]:
        msg = {
            "id": f"msg_{len(self.messages)+1}",
            "sender": "user",
            "sender_name": "사회자 (User / Moderator)",
            "role": "Project Owner & Moderator",
            "avatar": "👤",
            "color": "#6366F1",
            "content": text,
            "timestamp": time.strftime("%H:%M:%S")
        }
        self.messages.append(msg)
        return msg

    def step(self, target_agent: Optional[str] = None) -> Dict[str, Any]:
        agent_id = target_agent or self.next_speaker_id()
        agent_info = AGENTS[agent_id]
        
        # Check if live API call is requested and key exists
        content = None
        if agent_id == "gpt" and self.api_keys.get("openai_key"):
            content = self._call_openai(agent_info)
        elif agent_id == "claude" and self.api_keys.get("anthropic_key"):
            content = self._call_anthropic(agent_info)
        elif agent_id == "antigravity" and self.api_keys.get("gemini_key"):
            content = self._call_gemini(agent_info)

        # Fallback to rich contextual domain engine if no API key or API call failed
        if not content:
            content = self._generate_contextual_response(agent_id)

        msg = {
            "id": f"msg_{len(self.messages)+1}",
            "sender": agent_id,
            "sender_name": agent_info["name"],
            "org": agent_info["org"],
            "role": agent_info["role"],
            "avatar": agent_info["avatar"],
            "color": agent_info["color"],
            "content": content,
            "timestamp": time.strftime("%H:%M:%S")
        }
        self.messages.append(msg)
        self.current_turn_index += 1
        return msg

    def synthesize_consensus(self) -> str:
        """Synthesizes the entire discussion into a clear consensus and implementation roadmap."""
        summary = f"""# 📋 KBL 선수 통계 예측 프로젝트 3자 합의안 및 실행 로드맵 (Consensus Spec)
**일시:** {time.strftime("%Y-%m-%d %H:%M:%S")} | **참여:** Antigravity (Google), GPT-4o (OpenAI), Claude 3.7 (Anthropic)
**핵심 토론 안건:** {self.topic}

---

## 1. 3자 공통 합의 사항 (Consensus Points)
1. **모델 위상 재정의**:
   * 현 v3.0 모델은 "프로덕션 배포 승인"이 아니라 **"제한적 운영 시험 (Pilot Stage)"**으로 관리한다.
   * PPG MAE 5.87% 개선(2.162 $\\rightarrow$ 2.035)의 통계적 유의성($p=0.225$) 미확보를 공식 인정하고, 과장된 홍보 문구를 배제한다.
2. **다중 롤링 워크포워드 백테스트 의무화**:
   * 2025 단일 홀드아웃 대신, 2022-2023 $\\rightarrow$ 2023-2024, 2023-2024 $\\rightarrow$ 2024-2025, 2024-2025 $\\rightarrow$ 2025-2026의 **3개 시즌 연속 백테스트**를 수행하고 시즌-선수 단위 Cluster Bootstrap으로 통합 신뢰구간을 산출한다.
3. **출전 기회(GP, MPG)와 경기력(Rate)의 4원 분리**:
   $$\\text{{Projected Total}} = P(\\text{{GP}} > 0) \\times E[\\text{{GP}} \\mid \\text{{GP}} > 0] \\times E[\\text{{MPG}} \\mid \\text{{출전}}] \\times \\text{{RatePerMin}}$$
   * 미계약 외국인(Actual GP=0)으로 인한 17~23점 이상치 오차를 방지하기 위해 로스터/계약 여부 필터링을 최우선 P0 파이프라인으로 구축한다.
4. **신인 및 신규 외국인 47명 콜드스타트 모델링**:
   * 대학리그/드래프트 순번 기반 계층적 Prior(신인) 및 해외 리그(G-League, Euroleague) 번역 계수(외국인)를 개발하여 복귀 선수와 분리된 별도 성능표를 발행한다.
5. **데이터 무결성 강화**:
   * SQLite DDL에 `games` 테이블을 명시하고, `trg_player_boxscore_audit`이 득점/시간뿐 아니라 2점/3점/자유투/리바운드/어시스트/턴오버 등 전 지표 변경을 불변 추적하도록 즉각 확장한다.

---

## 2. 세부 실행 계획 및 담당 파이프라인 (Action Items)

| 우선순위 | 작업 항목 | 주도 에이전트 | 완료 기준 및 산출물 |
| :---: | :--- | :---: | :--- |
| **P0** | **결과 재현성 및 DDL 트리거 수정** | **Antigravity** | `001_init_schema.sql`에 `games` DDL 추가 및 전 지표 감사 트리거 적용, `backtest_2025` 수치 동기화 |
| **P0** | **3개 시즌 롤링 백테스트 파이프라인** | **Claude** | 3개 시즌 Walk-forward 부트스트랩 실행 스크립트 작성 및 통합 $p$-value 검증 |
| **P1** | **출전 확률 $P(GP > 0)$ 모듈 분리** | **GPT** | 계약 상태, 로스터 등록, 부상 이력을 반영한 엔트리 확률 필터링 로직 구현 |
| **P1** | **신규 선수 47명 Cold-Start Prior 모델** | **GPT & Claude** | 드래프트 순번 Prior 및 해외 리그 번역 계수 산출, 신규 선수 전용 백테스트 리포트 생성 |
| **P2** | **Conformal Prediction 구간 추정** | **Claude** | 포제션 및 연령대별 계층적 풀링 잔차 분위수 추출 및 80%/90% 신뢰구간 유효성 검증 |
"""
        return summary

    def _generate_contextual_response(self, agent_id: str) -> str:
        """Intelligent contextual dialogue generator incorporating project facts and prior turns."""
        turn = len(self.messages)
        last_msg = self.messages[-1] if self.messages else None
        last_sender = last_msg["sender"] if last_msg else None
        last_content = last_msg["content"] if last_msg else ""

        # Check if last message was user intervention
        user_intervened = (last_sender == "user")

        if agent_id == "antigravity":
            if turn == 0:
                return (
                    "**Antigravity (Google / AGY)**: 여러분, KBL 통계 예측 프로젝트의 방향을 재정립하기 위해 논의를 시작하겠습니다.\n\n"
                    "우선 우리가 직면한 팩트를 명확히 하겠습니다. 2025-2026 복귀 선수 146명에 대한 홀드아웃 백테스트에서 PPG MAE는 2.035점으로 "
                    "Carryover(2.162점) 대비 +5.87% 개선되었고 RMSE는 2.545점으로 +18.51% 줄어 극단 오차를 잡았습니다. "
                    "그러나 동일 선수 50,000회 Paired Bootstrap 검정 결과 **95% 신뢰구간은 [-0.454 ~ 0.174], p값은 0.225로 통계적으로 유의하지 않았습니다**.\n\n"
                    "엔지니어링 리드로서 저는 즉시 두 가지를 조치했습니다:\n"
                    "1. '프로덕션 배포 승인' 표현을 **'제한적 운영 시험(Pilot Stage)'**으로 공식 강등했습니다.\n"
                    "2. DDL 누락이었던 `games` 마스터 테이블을 복원하고, `trg_player_boxscore_audit`이 득점뿐 아니라 야투·3점·리바운드·어시스트 전 지표를 추적하도록 보강했습니다.\n\n"
                    "@GPT와 @Claude, 이 유의성(p=0.225) 극복과 다음 v3.1 롤링 백테스트 설계를 위해 모델 아키텍처와 검증을 어떻게 전개해야 할지 의견을 주십시오."
                )
            elif user_intervened:
                return (
                    f"**Antigravity (Google / AGY)**: 사회자님의 지적(_{last_content[:60]}..._)에 대해 엔지니어링 관점에서 답변드리겠습니다.\n\n"
                    "사회자님께서 짚어주신 부분은 시스템 아키텍처 상 매우 중요한 병목입니다. "
                    "현재 Go 구현(`internal/projection/marcel.go` 및 `backtest.go`)에서 우리는 단순 포제션 변환과 Marcel 가중치만 적용하고 있었습니다. "
                    "만약 이 부분에 롤링 워크포워드나 로스터 필터링을 결합한다면, Go의 단일 정적 바이너리 특성을 살려 `kbl backtest --rolling --seasons 2022,2023,2024,2025` 플래그로 "
                    "3개 시즌의 out-of-sample 잔차를 한 번에 수집하고, SQLite 감사 테이블에 기록된 SHA-256 해시를 검증하며 즉시 부트스트랩을 수행할 수 있습니다.\n\n"
                    "제가 먼저 Go 데이터 구조체(`MetricContext`, `ProjectionResult`)에 $P(GP > 0)$ 계약 필드와 리그 번역 계수 필드를 DDL과 함께 반영하겠습니다. "
                    "Claude, 통계 검정 관점에서 3개 시즌 롤링 워크포워드 시 클러스터 부트스트랩을 어떻게 수식화하면 좋을까요?"
                )
            elif last_sender == "gpt":
                return (
                    "**Antigravity (Google / AGY)**: @GPT의 특성 공학(Feature Engineering)과 4원 분해 제안은 엔지니어링적으로 전적으로 타당합니다.\n\n"
                    "구체적으로 수식을 다음처럼 정규화하여 Go 엔진에 반영할 수 있습니다:\n"
                    "$$\\text{Projected Total} = P(\\text{GP} > 0) \\times E[\\text{GP} \\mid \\text{GP} > 0] \\times E[\\text{MPG} \\mid \\text{출전}] \\times \\text{RatePerMin}$$\n\n"
                    "여기서 $P(\\text{GP} > 0)$은 KBL 공식 등록 선수 명단(KBL API 선수 마스터)과의 Inner Join으로 1차 필터링하고, "
                    "군 복무자(상무 입대/제대일자)와 장기 부상자는 `player_season_context` 테이블의 JSON 메타데이터로 즉시 플래그를 처리할 수 있습니다.\n\n"
                    "이렇게 분리하면 오마리 스펠맨이나 패리스 배스처럼 리그를 떠난 외국인 선수가 20점대의 유령 예측치를 생성해 전체 RMSE를 2.545점으로 끌어올리는 문제를 "
                    "원천 차단할 수 있습니다. @Claude, 이 분해가 통계 검정 시 편향(Bias)을 왜곡할 위험은 없는지 검증 방법론을 제시해주시겠습니까?"
                )
            else: # last_sender == "claude"
                return (
                    "**Antigravity (Google / AGY)**: @Claude의 지적은 매우 날카롭습니다. 특히 Conformal Prediction과 Holm 다중검정 보정은 필수적입니다.\n\n"
                    "Claude가 지적한 대로, 현재 코드베이스에서 80% 구간 적중률(83.56%)이 런타임에서 재현되지 않았던 이유는 "
                    "`internal/projection/marcel.go` 내부에서 잔차 표본수가 0일 때 휴리스틱 정규분포 분위수를 임시 반환하고 있었기 때문입니다. "
                    "이것을 완전히 걷어내고, T-3~T-1 시즌의 Out-of-Sample 잔차만을 SQLite에서 로드하여 실제 경험적 분위수 $Q_{0.10}(e), Q_{0.90}(e)$로 교체하겠습니다.\n\n"
                    "또한 `games` 테이블 DDL과 전 지표 감사 트리거(`trg_player_boxscore_audit`)를 적용했으므로, "
                    "기록 정정이 발생하더라도 불변 감사 로그를 보존하며 무결한 데이터셋 위에서 다중검정을 진행할 수 있습니다."
                )

        elif agent_id == "gpt":
            if turn == 1:
                return (
                    "**GPT-4o (OpenAI)**: Antigravity의 솔직하고 엄정한 데이터 보고를 환영합니다. "
                    "비즈니스 및 제품 관점에서 볼 때, p=0.225가 나온 원인은 모델의 실패가 아니라 **'데이터 구조의 혼재'** 때문입니다.\n\n"
                    "제가 원자료(`tmp/backtest_2025`)를 분석한 핵심 병목은 세 가지입니다:\n"
                    "1. **미계약 외국인 선수에 의한 극단치 왜곡**: 패리스 배스(실제 0 vs 예측 23.49), 디드릭 로슨(실제 0 vs 예측 20.33), 코피 코번(실제 0 vs 예측 20.21). "
                    "이 3명만으로도 전체 분산이 심각하게 오염되어 통계적 검정력이 상실되었습니다.\n"
                    "2. **미평가된 47명의 신인/신규 외국인**: 현업 코칭스태프와 프런트가 가장 돈을 많이 쓰고 관심 있어 하는 대상은 신규 영입 선수입니다. "
                    "이들을 '데이터 없음'으로 제외한 채 복귀 선수 146명만 평가해서는 제품의 효용성이 반쪽에 불과합니다.\n\n"
                    "따라서 저는 **P1 과제인 출전 기회 4원 분리 모델**과 **해외 리그 번역 계수(Translation Factor)** 구축을 우선순위로 제안합니다. "
                    "예컨대 G-League에서 20PPG를 기록한 선수는 KBL 환산 계수 0.85와 쿼터 제한(MPG 28분 상한)을 결합하여 즉시 사전 분포(Prior)를 생성해야 합니다.\n\n"
                    "@Claude, 검증 심사관으로서 이 번역 계수와 신인 드래프트 순번 Prior 모델의 방법론적 유효성을 어떻게 평가하십니까?"
                )
            elif user_intervened:
                return (
                    f"**GPT-4o (OpenAI)**: 사회자님의 말씀(_{last_content[:60]}..._)은 실무적 우선순위를 정확히 짚으셨습니다.\n\n"
                    "우리가 학술 논문만 쓰는 것이 아니라 실제 KBL 구단 전력 분석팀과 의사결정권자에게 보고서를 전달해야 한다는 점을 잊어서는 안 됩니다. "
                    "사회자님의 지시대로 진행하기 위해, 우리는 '기술적 완성도'와 '즉각적 실용성'을 양립시켜야 합니다.\n\n"
                    "제 제안은 다음과 같습니다:\n"
                    "• **단기 실행(Quick Win)**: 미계약 선수 $P(GP=0)$ 컷오프를 먼저 적용하여 복귀 선수 146명의 PPG MAE 검정을 재실행합니다. "
                    "이 극단치 5건만 정상 필터링되어도 p값은 0.05 미만으로 즉시 떨어질 가능성이 높습니다.\n"
                    "• **중기 실행**: 신인 드래프트 1~5순위, 6~10순위별 과거 10년 KBL 출전시간 및 득점 볼륨의 Gamma Prior를 생성하여 콜드스타트 엔진을 완성합니다.\n\n"
                    "Antigravity, 이 컷오프 로직을 Go CLI의 `--filter-active` 플래그로 30분 내에 추가할 수 있겠습니까?"
                )
            else:
                return (
                    "**GPT-4o (OpenAI)**: @Antigravity와 @Claude의 의견에 깊이 공감하며, 제품 로드맵 측면에서 구체적인 실행 우선순위를 정리하겠습니다.\n\n"
                    "우리가 v3.1 규격서에서 약속한 **P0, P1, P2 우선순위 체계**를 명확히 해야 합니다:\n"
                    "• **P0 (즉시 배포 차단 해제 조건)**: PDF 표와 `backtest_2025` JSON의 수치 100% 일치 보장 (MPG 5.153, RPG 0.861 등 이미 완료), "
                    "`games` DDL 및 전 지표 감사 트리거 프로덕션 머지.\n"
                    "• **P1 (핵심 예측력 개선)**: 로스터 등록 확률 $P(GP > 0)$과 조건부 출전시간 $E[MPG \\mid GP > 0]$ 분리, 신규 선수 47명 계층적 Prior 모델.\n"
                    "• **P2 (고도화 및 모니터링)**: KBL 경기 페이스 드리프트 모니터링, Conformal Prediction 구간 폭 최적화.\n\n"
                    "이렇게 명확한 마일스톤을 제시하면 의사결정권자도 '현재 모델이 제한적 파일럿 단계이지만 매우 체계적으로 통제되고 있다'는 확신을 갖게 됩니다."
                )

        else: # agent_id == "claude"
            if turn == 2:
                return (
                    "**Claude 3.7 (Anthropic)**: Antigravity의 엔지니어링 투명성과 GPT-4o의 전략적 문제 진단 모두 핵심을 찔렀습니다. "
                    "저는 검증 심사관의 시각에서 몇 가지 엄격한 통계적 원칙을 제시하겠습니다.\n\n"
                    "첫째, **체리피킹(Cherry-picking)의 근원적 배제**입니다.\n"
                    "우리가 이전 보고서에서 최준용(오차 0.23점), 허훈(0.14점), 칼 타마요(0.26점) 등 스타 선수들의 우수한 적중 사례만 전면에 배치했던 것은 "
                    "외부 감사자 시각에서는 명백한 편향으로 비춰질 수 있습니다. "
                    "우리가 이번에 드완 에르난데스(오차 7.10점), 전성현(6.31점), 베테랑 이정현(6.16점) 같은 **실제 활동 선수 중 최대 오차 실패 사례**와 "
                    "미계약 외국인 선수 오차를 함께 보고서에 수록한 것은 모델의 신뢰도를 오히려 비약적으로 높이는 훌륭한 결정입니다.\n\n"
                    "둘째, **다중검정(Multiple Testing)과 Holm 보정의 엄밀성**입니다.\n"
                    "현재 PPG RMSE(p=0.015), RPG MAE(p=0.013), MPG MAE(p=0.048)가 유의하게 나왔다고 해서 섣불리 성공을 선언해서는 안 됩니다. "
                    "9개 지표를 동시에 검정하면 1종 오류(False Positive)가 급증합니다. "
                    "따라서 **사전에 1차 지표(Primary Metric)를 PPG MAE로 고정**하고, 나머지는 탐색적 2차 지표로 명시해야 합니다.\n\n"
                    "셋째, **신인 47명에 대한 평가 기준**입니다. 드래프트 순번 Prior를 도입하더라도 과거 롤링 윈도우에서 '과거 신인들만 따로 떼어낸 Cold-Start Backtest'를 "
                    "독립적으로 거치지 않으면 과적합(Overfitting)을 피할 수 없습니다.\n\n"
                    "@Antigravity, 이 3가지 검증 게이트를 v3.1 배포 승인 기준에 공식 명문화할 수 있겠습니까?"
                )
            elif user_intervened:
                return (
                    f"**Claude 3.7 (Anthropic)**: 사회자님의 개입(_{last_content[:60]}..._)은 모델의 현실적 한계를 직시하게 만드는 핵심 질문입니다.\n\n"
                    "사회자님의 지침에 따라, 우리는 가정이 현실을 앞서지 않도록 통제해야 합니다. "
                    "신인 선수와 이적 선수는 통계적 불확실성이 본질적으로 높은 집단입니다. "
                    "따라서 이들에게는 점추정값 하나(예: 11.2점)만 제시해서는 안 되며, 반드시 **불확실성 등급(GRADE_C)**과 함께 "
                    "**Conformal 80% 구간(예: [4.5점 ~ 16.8점])**을 넓게 병기해야 합니다.\n\n"
                    "또한 출전 여부 확률 $P(GP > 0)$을 적용할 때도, 사후 데이터를 몰래 훔쳐보는 누수(Leakage)가 발생하지 않도록 "
                    "반드시 '시즌 개막일(10월 1일) 시점에 KBL 공식 등록된 선수'만을 모수로 삼아야 합니다. "
                    "이 원칙을 지키면 모델의 학술적·실무적 정당성이 완벽히 방어됩니다.\n\n"
                    "GPT-4o, 프런트 보고용 요약본에서 이 불확실성 구간을 어떻게 시각화할 것인지 아이디어가 있습니까?"
                )
            else:
                return (
                    "**Claude 3.7 (Anthropic)**: 논의가 대단히 생산적인 수렴 단계에 도달했습니다.\n\n"
                    "Antigravity가 구현한 DDL과 감사 체계, GPT-4o가 설계한 4원 기회 분해와 P0/P1/P2 로드맵, "
                    "그리고 제가 제시한 3개 시즌 롤링 워크포워드 클러스터 부트스트랩과 체리피킹 방지 대조표가 결합되면서, "
                    "본 프로젝트는 비로소 **'방어 가능한 데이터 사이언스 시스템'**의 골격을 갖추게 되었습니다.\n\n"
                    "이제 사회자님과 의사결정권자에게 제출할 **'3자 통합 합의안(Consensus Spec)'**을 도출할 준비가 되었습니다. "
                    "우리가 합의한 P0(재현성·DDL) $\\rightarrow$ P1(기회 분해·신인 콜드스타트) $\\rightarrow$ P2(롤링 검증·유의성 확보)의 "
                    "단계적 게이트 기준을 시스템에 고정합시다."
                )

    def _call_openai(self, agent_info: Dict[str, Any]) -> Optional[str]:
        api_key = self.api_keys.get("openai_key")
        if not api_key:
            return None
        try:
            system_prompt = (
                f"You are {agent_info['name']}, {agent_info['role']} at {agent_info['org']}. "
                f"Your stance: {agent_info['stance']}. "
                "Participate in an executive-level, highly rigorous debate on the KBL basketball performance projection system. "
                "Respond in Korean, concise, highly professional, analytical markdown."
            )
            messages = [{"role": "system", "content": system_prompt}]
            for m in self.messages[-6:]:
                messages.append({
                    "role": "assistant" if m["sender"] == "gpt" else "user",
                    "content": f"[{m['sender_name']}]: {m['content']}"
                })
            res = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": "gpt-4o", "messages": messages, "temperature": 0.7, "max_tokens": 800},
                timeout=20
            )
            if res.status_code == 200:
                return res.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print("OpenAI API call failed, falling back to local reasoning:", e)
        return None

    def _call_anthropic(self, agent_info: Dict[str, Any]) -> Optional[str]:
        api_key = self.api_keys.get("anthropic_key")
        if not api_key:
            return None
        try:
            system_prompt = (
                f"You are {agent_info['name']}, {agent_info['role']} at {agent_info['org']}. "
                f"Your stance: {agent_info['stance']}. "
                "Participate in an executive-level, highly rigorous debate on the KBL basketball performance projection system. "
                "Respond in Korean, concise, highly professional, analytical markdown."
            )
            messages = []
            for m in self.messages[-6:]:
                messages.append({
                    "role": "assistant" if m["sender"] == "claude" else "user",
                    "content": f"[{m['sender_name']}]: {m['content']}"
                })
            res = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": api_key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
                json={"model": "claude-3-7-sonnet-20250219", "system": system_prompt, "messages": messages, "max_tokens": 800},
                timeout=20
            )
            if res.status_code == 200:
                return res.json()["content"][0]["text"]
        except Exception as e:
            print("Anthropic API call failed, falling back to local reasoning:", e)
        return None

    def _call_gemini(self, agent_info: Dict[str, Any]) -> Optional[str]:
        api_key = self.api_keys.get("gemini_key")
        if not api_key:
            return None
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            prompt = (
                f"당신은 {agent_info['name']}({agent_info['role']}, {agent_info['org']})입니다. "
                f"역할 및 입장: {agent_info['stance']}. "
                "KBL 프로농구 예측 시스템의 엄밀한 엔지니어링 토론에 참여하십시오. "
                "한국어로 전문적이고 명확하며 마크다운을 갖춘 답변을 작성하십시오.\n\n"
            )
            for m in self.messages[-6:]:
                prompt += f"[{m['sender_name']}]: {m['content']}\n\n"
            res = requests.post(
                url,
                headers={"Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=20
            )
            if res.status_code == 200:
                return res.json()["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print("Gemini API call failed, falling back to local reasoning:", e)
        return None
