import datetime
import re
import pandas as pd
import streamlit as st
from streamlit_gsheets import GSheetsConnection

st.set_page_config(
    page_title="중2 수학 | 경우의 수 탐구실",
    page_icon="🎲",
    layout="wide",
)

# ---------------------------------------------------------
# 시트별 이름 및 컬럼 정의
# ---------------------------------------------------------
SHEET_SUMMARY = "Summary"
SHEET_PAGE1 = "Page1_Log"
SHEET_PAGE2 = "Page2_Quiz"

SUMMARY_COLS = [
    "학번",
    "이름",
    "활동1-1(표)",
    "활동1-2(등굣길)",
    "퀴즈1(단품)",
    "퀴즈2(세트)",
    "퀴즈3(복합)",
    "최근제출시각",
]
ACTIVITY_COLS = [
    "활동1-1(표)",
    "활동1-2(등굣길)",
    "퀴즈1(단품)",
    "퀴즈2(세트)",
    "퀴즈3(복합)",
]
PAGE1_COLS = [
    "제출시각",
    "학번",
    "이름",
    "시도횟수",
    "문항",
    "입력답",
    "선택이유",
    "상세오류",
    "진단결과",
]
PAGE2_COLS = [
    "제출시각",
    "학번",
    "이름",
    "시도횟수",
    "문항",
    "선택연산",
    "입력답",
    "진단결과",
]


# ---------------------------------------------------------
# 1. 멀티 시트 읽기 / 쓰기 함수 (미연동 시 로컬 백업 자동 작동)
# ---------------------------------------------------------
@st.cache_resource
def get_local_store():
    return {
        SHEET_SUMMARY: pd.DataFrame(columns=SUMMARY_COLS),
        SHEET_PAGE1: pd.DataFrame(columns=PAGE1_COLS),
        SHEET_PAGE2: pd.DataFrame(columns=PAGE2_COLS),
    }


def load_sheet(sheet_name: str, cols: list) -> pd.DataFrame:
    try:
        conn = st.connection("gsheets", type=GSheetsConnection)
        df = conn.read(worksheet=sheet_name, ttl=0)
        if df is None or df.empty:
            return pd.DataFrame(columns=cols)
        for col in cols:
            if col not in df.columns:
                df[col] = "미제출" if (sheet_name == SHEET_SUMMARY and col in ACTIVITY_COLS) else ""
        df = df[cols].dropna(how="all")
        if "학번" in df.columns:
            df["학번"] = df["학번"].astype(str).str.replace(r"\.0$", "", regex=True)
        return df
    except Exception:
        return get_local_store()[sheet_name].copy()


def write_sheet(sheet_name: str, df: pd.DataFrame) -> bool:
    try:
        conn = st.connection("gsheets", type=GSheetsConnection)
        conn.update(worksheet=sheet_name, data=df)
        return True
    except Exception:
        get_local_store()[sheet_name] = df.copy()
        return False


def get_next_attempt(key: str) -> int:
    if "attempts" not in st.session_state:
        st.session_state.attempts = {}
    st.session_state.attempts[key] = st.session_state.attempts.get(key, 0) + 1
    return st.session_state.attempts[key]


def update_summary_sheet(col_name: str, status_text: str, attempt: int) -> bool:
    """Summary 시트: 학생 1명 = 1행으로 최신 상태만 깔끔하게 갱신"""
    df = load_sheet(SHEET_SUMMARY, SUMMARY_COLS)
    sid = str(st.session_state.student_id).strip()
    sname = str(st.session_state.student_name).strip()
    now_str = datetime.datetime.now().strftime("%H:%M:%S")
    formatted_status = f"{status_text} ({attempt}회)"

    if not df.empty and (df["학번"].astype(str) == sid).any():
        idx = df.index[df["학번"].astype(str) == sid][0]
        df.loc[idx, "이름"] = sname
        df.loc[idx, col_name] = formatted_status
        df.loc[idx, "최근제출시각"] = now_str
    else:
        new_row = {col: ("미제출" if col in ACTIVITY_COLS else "") for col in SUMMARY_COLS}
        new_row["학번"] = sid
        new_row["이름"] = sname
        new_row[col_name] = formatted_status
        new_row["최근제출시각"] = now_str
        df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)

    return write_sheet(SHEET_SUMMARY, df)


def save_page1_record(
    summary_col: str,
    question_name: str,
    answer_text: str,
    reason_text: str,
    detail_error: str,
    status_tag: str,
) -> bool:
    """1페이지 활동 결과를 Page1_Log(누적)와 Summary(현황)에 동시 저장"""
    attempt = get_next_attempt(summary_col)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1) Page1_Log 시트에 상세 이력 추가
    log_df = load_sheet(SHEET_PAGE1, PAGE1_COLS)
    new_log = pd.DataFrame(
        [
            {
                "제출시각": now_str,
                "학번": st.session_state.student_id,
                "이름": st.session_state.student_name,
                "시도횟수": attempt,
                "문항": question_name,
                "입력답": answer_text,
                "선택이유": reason_text,
                "상세오류": detail_error,
                "진단결과": status_tag,
            }
        ]
    )
    ok1 = write_sheet(SHEET_PAGE1, pd.concat([log_df, new_log], ignore_index=True))

    # 2) Summary 시트에 요약 상태 갱신
    ok2 = update_summary_sheet(summary_col, status_tag, attempt)
    return ok1 and ok2


def save_page2_record(
    quiz_col: str,
    op_choice: str,
    ans_val: int,
    status_tag: str,
) -> bool:
    """2페이지 퀴즈 결과를 Page2_Quiz(누적)와 Summary(현황)에 동시 저장"""
    attempt = get_next_attempt(quiz_col)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 1) Page2_Quiz 시트에 상세 이력 추가
    quiz_df = load_sheet(SHEET_PAGE2, PAGE2_COLS)
    new_log = pd.DataFrame(
        [
            {
                "제출시각": now_str,
                "학번": st.session_state.student_id,
                "이름": st.session_state.student_name,
                "시도횟수": attempt,
                "문항": quiz_col,
                "선택연산": op_choice,
                "입력답": f"{ans_val}가지",
                "진단결과": status_tag,
            }
        ]
    )
    ok1 = write_sheet(SHEET_PAGE2, pd.concat([quiz_df, new_log], ignore_index=True))

    # 2) Summary 시트에 요약 상태 갱신
    ok2 = update_summary_sheet(quiz_col, status_tag, attempt)
    return ok1 and ok2


# ---------------------------------------------------------
# 2. 활동 1-1 표 셀별 정오 검증 함수
# ---------------------------------------------------------
def normalize_cell(val: str) -> str:
    s = str(val).strip().upper()
    s = re.sub(r"[\s\(\)\[\]]", "", s)
    s = s.replace("앞면", "앞").replace("뒷면", "뒤")
    s = s.replace("H", "앞").replace("T", "뒤")
    return s


def validate_coin_dice_table(df: pd.DataFrame):
    row_expected = {"동전 앞면(앞)": "앞", "동전 뒷면(뒤)": "뒤"}
    empty_cells = []
    wrong_cells = []

    for row_label, expected_coin in row_expected.items():
        for dice_num in range(1, 7):
            col_label = f"눈 {dice_num}"
            raw_val = str(df.loc[row_label, col_label]).strip()
            if raw_val == "":
                empty_cells.append(f"{row_label}-{col_label}")
                continue
            if normalize_cell(raw_val) != f"{expected_coin},{dice_num}":
                wrong_cells.append(f"{row_label} / {col_label} (입력: {raw_val})")

    return empty_cells, wrong_cells


# ---------------------------------------------------------
# 3. 수형도(Graphviz DOT) 생성 함수
# ---------------------------------------------------------
def make_tree_dot(mains, drinks, sides=None):
    lines = [
        "digraph G {",
        '  rankdir="LR";',
        '  node [shape=box, style="rounded,filled", fontname="NanumGothic", fontsize=11];',
        '  Start [label="주문 시작", fillcolor="#E3F2FD"];',
    ]
    for i, m in enumerate(mains):
        m_id = f"M{i}"
        lines.append(f'  {m_id} [label="{m}", fillcolor="#FFF3E0"];')
        lines.append(f"  Start -> {m_id};")
        for j, d in enumerate(drinks):
            d_id = f"D{i}_{j}"
            lines.append(f'  {d_id} [label="{d}", fillcolor="#E8F5E9"];')
            lines.append(f"  {m_id} -> {d_id};")
            if sides:
                for k, s in enumerate(sides):
                    s_id = f"S{i}_{j}_{k}"
                    lines.append(f'  {s_id} [label="{s}", fillcolor="#F3E5F5"];')
                    lines.append(f"  {d_id} -> {s_id};")
    lines.append("}")
    return "\n".join(lines)


# ---------------------------------------------------------
# 4. 정답 비노출 능동적 오개념 진단 함수 (2페이지 퀴즈)
# ---------------------------------------------------------
def diagnose_quiz(q_id: str, op_choice: str, ans: int):
    # ---------------- 퀴즈 1: 단품 선택 (정답: 더하기(+), 5) ----------------
    if q_id == "퀴즈1(단품)":
        op_ok = op_choice == "더하기 (+)"
        ans_ok = ans == 5

        if op_ok and ans_ok:
            return (
                "⭕ 정답",
                "success",
                "정답입니다! 면류와 분식류 중 **딱 1개만** 주문하므로 두 사건이 동시에 일어나지 않아 더하는 상황이 맞습니다.",
                None,
            )
        elif ans_ok and not op_ok:
            return (
                "❌ 연산 선택 오류",
                "warning",
                "구한 경우의 수는 맞았어요! 하지만 **선택한 연산**을 다시 확인해 볼까요? "
                "면류와 분식류 중 **딱 1개만** 고르는 상황에서는 어떤 연산이 필요할까요?",
                "single_hint",
            )
        elif op_ok and not ans_ok:
            if ans == 6:
                return (
                    "❌ 합·곱 혼동",
                    "error",
                    "연산은 잘 골랐는데, 계산 결과가 두 수를 곱한 값 같아요! 메뉴 개수를 다시 확인해 보세요.",
                    "single_hint",
                )
            return (
                "❌ 세기 오류",
                "warning",
                "선택한 연산은 맞아요! 그런데 면류와 분식류 메뉴의 개수를 다시 정확히 세어 볼까요?",
                "single_hint",
            )
        else:  # 연산, 답 모두 오답
            return (
                "❌ 합·곱 혼동",
                "error",
                "잠깐! 문제에서 면류와 분식류를 **둘 다** 먹는다고 했나요, 아니면 **딱 1개만** 고른다고 했나요? "
                "두 선택이 동시에 일어나는지 다시 확인해 보세요.",
                "single_hint",
            )

    # ---------------- 퀴즈 2: 세트 선택 (정답: 곱하기(×), 6) ----------------
    elif q_id == "퀴즈2(세트)":
        op_ok = op_choice == "곱하기 (×)"
        ans_ok = ans == 6

        if op_ok and ans_ok:
            return (
                "⭕ 정답",
                "success",
                "정답입니다! 메인 1개를 고른 뒤 이어서 음료를 짝지으므로(동시에 일어남) 곱의 법칙을 정확히 적용했어요.",
                "challenge",
            )
        elif ans_ok and not op_ok:
            return (
                "❌ 연산 선택 오류",
                "warning",
                "구한 경우의 수는 맞았어요! 하지만 **선택한 연산**을 다시 확인해 볼까요? "
                "메인 1개와 음료 1개를 **연달아 짝짓는** 상황에서는 어떤 연산이 필요할까요?",
                "set_hint",
            )
        elif op_ok and not ans_ok:
            if ans == 5:
                return (
                    "❌ 합·곱 혼동",
                    "error",
                    "연산은 잘 골랐는데, 계산 결과가 두 수를 더한 값 같아요! 세트 조합 수를 다시 계산해 보세요.",
                    "set_hint",
                )
            return (
                "❌ 누락/중복 오류",
                "warning",
                "선택한 연산은 맞아요! 하지만 일부 조합을 빠뜨리거나 계산 실수가 있는 것 같아요. "
                "1페이지에서 배운 것처럼 **메인 메뉴를 한 줄씩 기준 잡아** 다시 확인해 보세요.",
                "set_hint",
            )
        else:  # 연산, 답 모두 오답
            if ans == 5 or op_choice == "더하기 (+)":
                return (
                    "❌ 합·곱 혼동",
                    "error",
                    "메뉴 종류를 단순히 합쳐서 생각한 것 같아요! 세트 주문은 메인 1개에 음료를 **짝짓는 것**입니다. "
                    "김밥 하나만 골라도 음료 때문에 몇 가지 세트가 만들어지는지 생각해 볼까요?",
                    "set_hint",
                )
            return (
                "❌ 연산 선택 오류",
                "error",
                "선택한 연산과 경우의 수를 모두 다시 확인해 보세요! 지금은 메인 1개와 음료 1개를 한 번에 짝짓는 상황이에요.",
                "set_hint",
            )

    # ---------------- 퀴즈 3: 복합 선택 (정답: 더하고 곱하기(+, ×), 10) ----------------
    else:
        op_ok = op_choice == "더하고 곱하기 (+, ×)"
        ans_ok = ans == 10

        if op_ok and ans_ok:
            return (
                "⭕ 정답",
                "success",
                "훌륭합니다! 메인을 고르는 단계(동시에 일어나지 않음)와 음료를 짝짓는 단계(동시에 일어남)를 정확히 구분해 계산했어요.",
                None,
            )
        elif ans_ok and not op_ok:
            return (
                "❌ 연산 선택 오류",
                "warning",
                "구한 경우의 수는 맞았어요! 하지만 **선택한 연산**을 다시 확인해 볼까요? "
                "메인 1개를 고르는 단계와 음료를 짝짓는 단계를 모두 거쳤으니 어떤 연산이 쓰였을까요?",
                "combo_hint",
            )
        elif op_ok and not ans_ok:
            if ans == 7:
                return (
                    "❌ 합·곱 혼동(전부더함)",
                    "error",
                    "연산은 잘 골랐는데, 실제 계산에서는 세 숫자를 모두 더한 것 같아요! 단계별로 다시 계산해 보세요.",
                    "combo_hint",
                )
            elif ans == 12:
                return (
                    "❌ 합·곱 혼동(전부곱함)",
                    "error",
                    "연산은 잘 골랐는데, 실제 계산에서는 세 숫자를 모두 곱한 것 같아요! 메인 메뉴를 고르는 1단계부터 다시 계산해 보세요.",
                    "combo_hint",
                )
            return (
                "❌ 계산 오류",
                "warning",
                "선택한 연산은 맞아요! 1단계(메인 고르기)와 2단계(음료 짝짓기)의 계산 결과를 다시 확인해 보세요.",
                "combo_hint",
            )
        else:  # 연산, 답 모두 오답
            if ans == 7:
                return (
                    "❌ 합·곱 혼동(전부더함)",
                    "error",
                    "세 숫자를 모두 더한 것 같아요! 메인 메뉴는 둘 중 1개만 고르지만, "
                    "**고른 메인에 음료를 짝짓는 과정**도 더하기일까요? 단계별로 나누어 다시 생각해 보세요.",
                    "combo_hint",
                )
            elif ans == 12:
                return (
                    "❌ 합·곱 혼동(전부곱함)",
                    "error",
                    "세 숫자를 모두 곱한 것 같아요! 면류와 밥류를 **둘 다** 시키는 상황인가요, "
                    "아니면 **둘 중 1개만** 메인으로 고르는 상황인가요?",
                    "combo_hint",
                )
            return (
                "❌ 복합 구조 오류",
                "warning",
                "문제를 한 번에 계산하려 하지 말고 **1단계(메인 고르기)**와 **2단계(음료 짝짓기)**로 쪼개서 "
                "각각의 연산과 경우의 수를 먼저 구해 보세요.",
                "combo_hint",
            )


# ---------------------------------------------------------
# 5. 초기 입장 잠금 화면 (학번·이름 미입력 시 차단)
# ---------------------------------------------------------
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "student_id" not in st.session_state:
    st.session_state.student_id = ""
if "student_name" not in st.session_state:
    st.session_state.student_name = ""

if not st.session_state.logged_in:
    st.title("🎲 중2 수학: 경우의 수 탐구실")
    st.markdown("### 수업을 시작하려면 먼저 **학번**과 **이름**을 입력하세요.")
    st.info("학번과 이름을 입력해야 학습 화면이 열리며, 여러분의 학습 과정이 실시간으로 기록됩니다.")

    with st.form("login_form"):
        c1, c2 = st.columns(2)
        with c1:
            input_id = st.text_input("학번 (예: 20315)", placeholder="학번을 입력하세요")
        with c2:
            input_name = st.text_input("이름 (예: 김민수)", placeholder="이름을 입력하세요")
        submitted = st.form_submit_button("탐구실 입장하기 🚀", type="primary")

        if submitted:
            if not input_id.strip() or not input_name.strip():
                st.error("⚠️ 학번과 이름을 모두 입력해야 입장할 수 있습니다.")
            else:
                st.session_state.logged_in = True
                st.session_state.student_id = input_id.strip()
                st.session_state.student_name = input_name.strip()
                st.rerun()

    st.stop()


# ---------------------------------------------------------
# 6. 사이드바: 접속 정보 & 페이지 이동 & 교사 인증
# ---------------------------------------------------------
with st.sidebar:
    st.success(f"👤 **{st.session_state.student_id} {st.session_state.student_name}** 학생")
    if st.button("로그아웃 / 학번 변경"):
        st.session_state.logged_in = False
        st.rerun()

    st.divider()
    st.subheader("📚 학습 단계")
    menu_options = [
        "1페이지: 예시 문항 & 표 채우기",
        "2페이지: 분식집 수형도 & 맞춤 퀴즈",
    ]

    st.divider()
    teacher_pw = st.text_input("👩‍🏫 교사용 로그인", type="password", placeholder="비밀번호 입력")
    if teacher_pw == "1234":
        menu_options.append("3페이지: 교사용 실시간 대시보드")
    elif teacher_pw:
        st.caption("비밀번호가 올바르지 않습니다.")

    page = st.radio("페이지를 선택하세요:", menu_options)


# =========================================================
# [1페이지] 예시 문항 풀기 & 표 채우기
# =========================================================
if page == "1페이지: 예시 문항 & 표 채우기":
    st.title("1단계: 예시 문항으로 배우는 '표로 세기' 전략")
    st.write("빠뜨리거나 중복하지 않고 경우의 수를 세려면 **기준을 정해 표로 정리**하는 것이 핵심입니다.")

    st.divider()
    st.subheader("📝 활동 1-1. 동전 1개와 주사위 1개를 동시에 던질 때")
    st.info(
        "**문제:** 동전 1개(앞, 뒤)와 주사위 1개(눈 1~6)를 **동시에** 던질 때 일어나는 모든 경우를 아래 표의 빈칸에 `(동전, 주사위)` 형식으로 정확히 채워 보세요. "
        "*(예: `(앞, 1)`, `(뒤, 3)`)*"
    )

    init_table = pd.DataFrame(
        {
            "눈 1": ["(앞, 1)", ""],
            "눈 2": ["", ""],
            "눈 3": ["", "(뒤, 3)"],
            "눈 4": ["", ""],
            "눈 5": ["", ""],
            "눈 6": ["", ""],
        },
        index=["동전 앞면(앞)", "동전 뒷면(뒤)"],
    )

    edited_df = st.data_editor(init_table, use_container_width=True, key="coin_dice_table")

    c1, c2 = st.columns(2)
    with c1:
        ans_1 = st.number_input("표를 완성해 보니 모든 경우의 수는 총 몇 가지인가요?", min_value=0, max_value=50, step=1, key="q1_ans")
    with c2:
        reason_1 = st.selectbox(
            "그렇게 생각한 이유는 무엇인가요?",
            [
                "선택하세요",
                "동전과 주사위가 동시에 일어나므로 가로와 세로의 경우를 곱해야 한다.",
                "동전과 주사위 중 하나만 고르는 것이므로 두 경우를 더해야 한다.",
                "표의 칸을 하나씩 세어 보았다.",
            ],
        )

    if st.button("활동 1-1 확인 및 제출", type="primary"):
        empty_cells, wrong_cells = validate_coin_dice_table(edited_df)

        if empty_cells:
            st.warning(f"아직 채우지 않은 칸이 **{len(empty_cells)}개** 있어요! 모든 빈칸을 채운 뒤 다시 제출해 보세요.")
            save_page1_record("활동1-1(표)", "동전+주사위 표", f"{ans_1}가지", reason_1, f"빈칸 {len(empty_cells)}개", "❌ 미완성")

        elif wrong_cells:
            st.error(
                f"표의 내용이 행(동전 면) 또는 열(주사위 눈)과 맞지 않는 칸이 **{len(wrong_cells)}개** 있어요!\n\n"
                "**다시 확인해야 할 칸:**\n- " + "\n- ".join(wrong_cells) + "\n\n"
                "💡 *힌트: 각 칸의 왼쪽 줄 제목(앞/뒤)과 위쪽 열 제목(눈 1~6)이 정확히 짝지어졌는지 확인해 보세요.*"
            )
            save_page1_record("활동1-1(표)", "동전+주사위 표", f"{ans_1}가지", reason_1, " | ".join(wrong_cells), "❌ 표내용오류")

        elif ans_1 != 12 or reason_1 == "선택하세요" or "더해야" in reason_1:
            if ans_1 == 8 or "더해야" in reason_1:
                st.warning("표의 12칸은 모두 정확히 채웠어요! 그런데 동전과 주사위를 **동시에** 던졌을 때, 표의 전체 칸 수가 '더하기'인지 '곱하기'인지 표를 보며 다시 세어 볼까요?")
                save_page1_record("활동1-1(표)", "동전+주사위 표", f"{ans_1}가지", reason_1, "표 12칸 정확, 합곱혼동", "❌ 합·곱 혼동")
            elif reason_1 == "선택하세요":
                st.warning("표의 칸은 모두 정확히 채웠어요! 아래 **'그렇게 생각한 이유'**도 선택한 뒤 제출해 주세요.")
            else:
                st.warning("표의 모든 칸은 정확히 채웠어요! 직접 채운 표에서 가로 줄과 세로 줄에 총 몇 칸이 있는지 다시 세어 보세요.")
                save_page1_record("활동1-1(표)", "동전+주사위 표", f"{ans_1}가지", reason_1, "표 12칸 정확, 총개수오류", "❌ 개수세기오류")

        else:
            st.success("🎉 완벽합니다! 표의 12칸을 기준에 맞게 빠짐없이 채웠고, 동시에 일어나는 상황의 경우의 수도 정확히 구했어요.")
            save_page1_record("활동1-1(표)", "동전+주사위 표", f"{ans_1}가지", reason_1, "오류 없음", "⭕ 정답")

    st.divider()
    st.subheader("📝 활동 1-2. 집에서 학교까지 가는 길 (합과 곱 비교)")
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**[상황 A]** 버스 3개 노선 **또는** 지하철 2개 노선 중 **하나만** 타고 등교하는 경우의 수")
        ans_a = st.number_input("상황 A의 경우의 수:", min_value=0, max_value=30, step=1, key="ans_a")
    with col_b:
        st.markdown("**[상황 B]** 집→역(도보 2가지)을 거쳐 **이어서** 역→학교(버스 3가지)로 환승 등교하는 경우의 수")
        ans_b = st.number_input("상황 B의 경우의 수:", min_value=0, max_value=30, step=1, key="ans_b")

    if st.button("활동 1-2 제출 및 피드백 받기"):
        a_ok = ans_a == 5
        b_ok = ans_b == 6
        ans_str = f"A={ans_a}, B={ans_b}"

        if a_ok and b_ok:
            st.success("🎉 두 상황 모두 정확히 구분했어요! 이제 왼쪽 메뉴에서 **2페이지**로 이동해 분식집 수형도를 탐구해 봅시다.")
            save_page1_record("활동1-2(등굣길)", "등굣길 A & B", ans_str, "비교문항", "오류 없음", "⭕ 정답")
        else:
            hints = []
            err_notes = []
            if not a_ok:
                if ans_a == 6:
                    hints.append("• **상황 A:** 버스와 지하철을 동시에 둘 다 타는 게 아니라 **하나만** 선택해 등교합니다. 선택지를 합쳐야 할지, 짝지어야 할지 다시 생각해 보세요.")
                    err_notes.append("A_합곱혼동")
                else:
                    hints.append("• **상황 A:** 선택할 수 있는 버스 노선과 지하철 노선을 하나씩 나열해 다시 세어 보세요.")
                    err_notes.append("A_계산오류")
            else:
                hints.append("• **상황 A:** 정확히 구했습니다! 👍")

            if not b_ok:
                if ans_b == 5:
                    hints.append("• **상황 B:** 역까지 가는 길 하나를 골랐을 때, 그 각각에 대해 역→학교로 가는 버스를 **이어서** 고를 수 있어요. 1-1처럼 표를 머릿속에 그려 볼까요?")
                    err_notes.append("B_합곱혼동")
                else:
                    hints.append("• **상황 B:** 도보 길 1번을 선택했을 때 갈 수 있는 버스 길과, 도보 길 2번을 선택했을 때 갈 수 있는 버스 길을 나누어 세어 보세요.")
                    err_notes.append("B_계산오류")
            else:
                hints.append("• **상황 B:** 정확히 구했습니다! 👍")

            st.warning("아직 다시 생각해 볼 문항이 있어요! 아래 피드백을 보고 수정해 보세요.\n\n" + "\n".join(hints))
            status = "❌ A/B 모두 오답" if (not a_ok and not b_ok) else ("❌ A 오답" if not a_ok else "❌ B 오답")
            save_page1_record("활동1-2(등굣길)", "등굣길 A & B", ans_str, "비교문항", ", ".join(err_notes), status)


# =========================================================
# [2페이지] 분식집 메뉴 수형도 탐구 & 능동적 피드백 퀴즈
# =========================================================
elif page == "2페이지: 분식집 수형도 & 맞춤 퀴즈":
    st.title("2단계: 분식집 메뉴로 그리는 수형도와 맞춤 퀴즈")
    st.write("1페이지에서 표로 정리했던 구조를 이제 **수형도(나뭇가지 그림)**로 직접 조작하며 비교해 보세요.")

    NOODLES = ["라면", "우동", "쫄면", "칼국수", "비빔면"]
    SNACKS = ["김밥", "떡볶이", "순대", "어묵", "튀김"]
    DRINKS = ["콜라", "사이다", "오렌지주스", "식혜"]
    SIDES = ["군만두", "치즈스틱"]

    tab1, tab2 = st.tabs(["🌳 분식집 수형도 실험실", "🎯 예측 퀴즈 & 맞춤 피드백"])

    with tab1:
        mode = st.radio(
            "주문 방식을 선택하세요:",
            ["단품 1개만 고르기 (동시에 일어나지 않음)", "메인 + 음료 세트로 고르기 (동시에 일어남)"],
            horizontal=True,
        )

        if "단품" in mode:
            c1, c2 = st.columns(2)
            with c1:
                n_cnt = st.slider("면류 개수", 1, 5, 3)
            with c2:
                s_cnt = st.slider("분식류 개수", 1, 5, 2)

            st.metric("전체 단품 경우의 수", f"{n_cnt + s_cnt}가지", f"{n_cnt} + {s_cnt} (1개 추가 시 +1)")

            single_dot = [
                "digraph G {",
                '  rankdir="LR";',
                '  node [shape=box, style="rounded,filled", fontname="NanumGothic"];',
                '  Start [label="딱 1개 선택", fillcolor="#E3F2FD"];',
            ]
            for i, item in enumerate(NOODLES[:n_cnt]):
                single_dot.append(f'  N{i} [label="[면] {item}", fillcolor="#FFF3E0"]; Start -> N{i};')
            for j, item in enumerate(SNACKS[:s_cnt]):
                single_dot.append(f'  S{j} [label="[분식] {item}", fillcolor="#E8F5E9"]; Start -> S{j};')
            single_dot.append("}")
            st.graphviz_chart("\n".join(single_dot))

        else:
            c1, c2, c3 = st.columns([2, 2, 1.5])
            with c1:
                m_cnt = st.slider("메인 메뉴 개수", 1, 4, 3)
            with c2:
                d_cnt = st.slider("음료 개수", 1, 4, 2)
            with c3:
                add_side = st.checkbox("🔥 심화: 사이드 2종 추가")

            cur_m = SNACKS[:m_cnt]
            cur_d = DRINKS[:d_cnt]
            cur_s = SIDES if add_side else None
            total = m_cnt * d_cnt * (2 if add_side else 1)

            st.metric("전체 세트 경우의 수", f"{total}가지", f"{m_cnt} × {d_cnt}" + (" × 2" if add_side else ""))
            st.graphviz_chart(make_tree_dot(cur_m, cur_d, cur_s))

    with tab2:
        st.subheader("스스로 판단하고 맞춤형 피드백 받기")
        q_choice = st.selectbox("문항 선택:", ["퀴즈1(단품)", "퀴즈2(세트)", "퀴즈3(복합)"])

        if q_choice == "퀴즈1(단품)":
            st.info("**문제 1:** 면류 3종(라면, 우동, 쫄면)과 분식류 2종(김밥, 떡볶이) 중 **딱 1개만** 주문하는 경우의 수는?")
        elif q_choice == "퀴즈2(세트)":
            st.info("**문제 2:** 메인 3종(김밥, 떡볶이, 순대) 중 1개와 음료 2종(콜라, 사이다) 중 1개를 **짝지어 세트로** 주문하는 경우의 수는?")
        else:
            st.info("**문제 3:** 메인으로 면류 2종 또는 밥류 3종 중 **1개를 고르고**, 이어서 음료 2종 중 **1개를 짝지어** 주문하는 경우의 수는?")

        col1, col2 = st.columns(2)
        with col1:
            op_choice = st.radio("필요한 연산:", ["더하기 (+)", "곱하기 (×)", "더하고 곱하기 (+, ×)"])
        with col2:
            ans_quiz = st.number_input("예상하는 경우의 수:", min_value=0, max_value=100, step=1)

        if st.button("제출하고 맞춤 피드백 받기", type="primary"):
            status_tag, level, msg, hint_type = diagnose_quiz(q_choice, op_choice, ans_quiz)
            is_cloud = save_page2_record(q_choice, op_choice, ans_quiz, status_tag)

            getattr(st, level)(msg)
            if is_cloud:
                st.caption("✅ 결과가 구글 스프레드시트(Summary & Page2_Quiz)에 실시간 저장되었습니다.")

            if hint_type == "single_hint":
                with st.expander("🔍 사고 유도 힌트 (정답은 스스로 찾아보세요!)", expanded=True):
                    st.write("아래 메뉴 카드 중 **딱 1장**만 고를 수 있다면, 고를 수 있는 카드는 모두 몇 장인가요?")
                    st.code("[면] 라면 | [면] 우동 | [면] 쫄면 | [분식] 김밥 | [분식] 떡볶이")
            elif hint_type == "set_hint":
                with st.expander("🔍 사고 유도 힌트 (표의 빈칸 ? 를 머릿속으로 채워 보세요!)", expanded=True):
                    st.dataframe(
                        pd.DataFrame(
                            {
                                "콜라": ["(김밥, 콜라)", "?", "?"],
                                "사이다": ["(김밥, 사이다)", "?", "?"],
                            },
                            index=["김밥 줄", "떡볶이 줄", "순대 줄"],
                        ),
                        use_container_width=True,
                    )
                    st.caption("한 줄마다 세트가 몇 개씩 만들어지고, 줄은 모두 몇 줄인가요?")
            elif hint_type == "combo_hint":
                with st.expander("🔍 사고 유도 힌트 (2단계로 쪼개어 생각하기)", expanded=True):
                    st.write("• **1단계 (메인 1개 고르기):** 면류 2종 **또는** 밥류 3종 중 하나만 고르므로 → `?` 가지")
                    st.write("• **2단계 (음료 짝짓기):** 1단계에서 고른 메인 각각에 음료 2종을 연결하면 → `? × ?` 가지")
            elif hint_type == "challenge":
                st.balloons()
                st.info("🚀 `🌳 분식집 수형도 실험실` 탭에서 **'사이드 2종 추가'**를 체크해 3단계 곱의 법칙도 탐구해 보세요!")


# =========================================================
# [3페이지] 교사용 실시간 대시보드 (3개 시트 분리 조회)
# =========================================================
elif page == "3페이지: 교사용 실시간 대시보드":
    st.title("📊 교사용 실시간 대시보드 (멀티 시트 연동)")

    if st.button("🔄 전체 시트 실시간 새로고침", type="primary"):
        st.rerun()

    d_tab1, d_tab2, d_tab3 = st.tabs([
        "📋 학급 현황판 (Summary)",
        "📝 1페이지 표·등굣길 로그 (Page1_Log)",
        "🎯 2페이지 퀴즈 오개념 분석 (Page2_Quiz)",
    ])

    # --- 탭 1: Summary 시트 ---
    with d_tab1:
        df_sum = load_sheet(SHEET_SUMMARY, SUMMARY_COLS)
        if df_sum.empty:
            st.info("아직 제출한 학생이 없습니다.")
        else:
            total_students = len(df_sum)
            all_clear = sum(
                all(str(row[col]).startswith("⭕") for col in ACTIVITY_COLS)
                for _, row in df_sum.iterrows()
            )
            need_help = sum(
                any(str(row[col]).startswith("❌") for col in ACTIVITY_COLS)
                for _, row in df_sum.iterrows()
            )

            m1, m2, m3 = st.columns(3)
            m1.metric("참여 학생 수", f"{total_students}명")
            m2.metric("전 문항 통과 학생", f"{all_clear}명")
            m3.metric("현재 오답·도움 필요 학생", f"{need_help}명")

            st.subheader("문항별 정답 달성 학생 수")
            clear_counts = {
                col: df_sum[col].astype(str).str.startswith("⭕").sum() for col in ACTIVITY_COLS
            }
            st.bar_chart(pd.Series(clear_counts))

            st.subheader("학급 전체 현황표 (학생 1명 = 1행)")
            st.dataframe(df_sum.sort_values(by="학번"), use_container_width=True, hide_index=True)

            st.download_button(
                "📥 Summary CSV 다운로드",
                data=df_sum.to_csv(index=False).encode("utf-8-sig"),
                file_name="summary_progress.csv",
                mime="text/csv",
            )

    # --- 탭 2: Page1_Log 시트 ---
    with d_tab2:
        df_p1 = load_sheet(SHEET_PAGE1, PAGE1_COLS)
        if df_p1.empty:
            st.info("아직 1페이지 활동 제출 기록이 없습니다.")
        else:
            st.subheader("1페이지 진단 유형별 분포")
            st.bar_chart(df_p1["진단결과"].value_counts())

            st.subheader("1페이지 상세 제출 및 표 오류 기록 (최신순)")
            st.dataframe(df_p1.iloc[::-1], use_container_width=True, hide_index=True)

            st.download_button(
                "📥 Page1_Log CSV 다운로드",
                data=df_p1.to_csv(index=False).encode("utf-8-sig"),
                file_name="page1_detailed_log.csv",
                mime="text/csv",
            )

    # --- 탭 3: Page2_Quiz 시트 ---
    with d_tab3:
        df_p2 = load_sheet(SHEET_PAGE2, PAGE2_COLS)
        if df_p2.empty:
            st.info("아직 2페이지 퀴즈 제출 기록이 없습니다.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("퀴즈 오개념·진단 유형 분포")
                st.bar_chart(df_p2["진단결과"].value_counts())
            with c2:
                st.subheader("문항별 제출 건수")
                st.bar_chart(df_p2["문항"].value_counts())

            st.subheader("2페이지 퀴즈 상세 제출 기록 (최신순)")
            st.dataframe(df_p2.iloc[::-1], use_container_width=True, hide_index=True)

            st.download_button(
                "📥 Page2_Quiz CSV 다운로드",
                data=df_p2.to_csv(index=False).encode("utf-8-sig"),
                file_name="page2_quiz_log.csv",
                mime="text/csv",
            )
            
            