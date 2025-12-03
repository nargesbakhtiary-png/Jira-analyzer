import streamlit as st
import requests
from requests.auth import HTTPBasicAuth
import pandas as pd
import openai
import os
openai.api_key = os.getenv("OPENAI_API_KEY")

st.set_page_config(page_title="Jira Sprint Analyzer", page_icon="⚡")

# -----------------------------
# Helper: Jira API Functions
# -----------------------------
def jira_get(url, user, pwd):
    try:
        response = requests.get(
            url,
            auth=HTTPBasicAuth(user, pwd),
            timeout=10
        )
        if response.status_code == 200:
            return response.json(), None
        else:
            return None, f"Error {response.status_code}: {response.text}"
    except Exception as e:
        return None, str(e)

# -----------------------------
# Streamlit State
# -----------------------------
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if "base_url" not in st.session_state:
    st.session_state.base_url = ""

if "username" not in st.session_state:
    st.session_state.username = ""

if "password" not in st.session_state:
    st.session_state.password = ""

# -----------------------------
# PAGE 1: LOGIN
# -----------------------------
if not st.session_state.authenticated:
    st.title("⚡ Jira Sprint Analyzer - Login")

    base_url = st.text_input("Jira URL", placeholder="https://jira.company.com")
    username = st.text_input("Username", placeholder="your.email@company.com")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        test_url = f"{base_url}/rest/api/2/project"
        st.write("🔍 Checking credentials...")

        data, err = jira_get(test_url, username, password)

        if err:
            st.error(f"❌ Login failed: {err}")
        else:
            st.success("✅ Login successful!")
            st.session_state.authenticated = True
            st.session_state.base_url = base_url
            st.session_state.username = username
            st.session_state.password = password
            st.rerun()
    st.stop()

# -----------------------------
# PAGE 2: SELECT PROJECT
# -----------------------------
st.title("📁 Select Project")

projects_url = f"{st.session_state.base_url}/rest/api/2/project"
projects, err = jira_get(projects_url, st.session_state.username, st.session_state.password)

if err:
    st.error(f"Failed to load projects: {err}")
    st.stop()

project_list = {p["name"]: p["key"] for p in projects}
selected_project = st.selectbox("Choose a Project", list(project_list.keys()))

if not selected_project:
    st.stop()

project_key = project_list[selected_project]

# -----------------------------
# Load boards
# -----------------------------
all_boards = []
start_at = 0
max_results = 100

while True:
    boards_url = f"{st.session_state.base_url}/rest/agile/1.0/board?projectKey={project_key}&startAt={start_at}&maxResults={max_results}"
    boards_page, err = jira_get(boards_url, st.session_state.username, st.session_state.password)
    if err:
        st.error(f"Error loading boards: {err}")
        st.stop()
    all_boards.extend(boards_page.get("values", []))
    if boards_page.get("isLast", True):
        break
    start_at += max_results

if not all_boards:
    st.error("No boards found for this project.")
    st.stop()

board_names = {b["name"]: b["id"] for b in all_boards}
selected_board = st.selectbox("Choose Board", list(board_names.keys()))
board_id = board_names[selected_board]

# -----------------------------
# PAGE 3: SELECT SPRINT
# -----------------------------
sprint_url = f"{st.session_state.base_url}/rest/agile/1.0/board/{board_id}/sprint"
sprints, err = jira_get(sprint_url, st.session_state.username, st.session_state.password)

if err:
    st.error(f"Error loading sprints: {err}")
    st.stop()

if "values" not in sprints or len(sprints["values"]) == 0:
    st.warning("No sprints found for this board.")
    st.stop()

sprint_names = {s["name"]: s["id"] for s in sprints["values"]}
selected_sprint = st.selectbox("Choose Sprint", list(sprint_names.keys()))
sprint_id = sprint_names[selected_sprint]

# -----------------------------
# PAGE 4: FETCH, ANALYZE & AI
# -----------------------------
if st.button("Analyze Sprint"):
    st.write(f"🚀 Analyzing project *{selected_project}*, sprint *{selected_sprint}*…")
    
    # Fetch issues
    start_at = 0
    max_results = 50
    issue_list = []
    while True:
        issues_url = f"{st.session_state.base_url}/rest/agile/1.0/sprint/{sprint_id}/issue?startAt={start_at}&maxResults={max_results}"
        issues_page, err = jira_get(issues_url, st.session_state.username, st.session_state.password)
        if err:
            st.error(f"Error loading issues: {err}")
            st.stop()
        issue_list.extend(issues_page.get("issues", []))
        if start_at + max_results >= issues_page.get("total", 0):
            break
        start_at += max_results

    # Prepare DataFrame safely
    data = []
    for i in issue_list:
        fields = i.get("fields") or {}
        assignee = fields.get("assignee") or {}
        data.append({
            "Key": i.get("key", ""),
            "Summary": fields.get("summary", ""),
            "Assignee": assignee.get("displayName", "Unassigned"),
            "Status": fields.get("status", {}).get("name", "Unknown"),
            "Type": fields.get("issuetype", {}).get("name", "Unknown"),
            "Original Estimate (h)": fields.get("timeoriginalestimate", 0)/3600 if fields.get("timeoriginalestimate") else 0,
            "Time Spent (h)": fields.get("timespent", 0)/3600 if fields.get("timespent") else 0,
        })
    df = pd.DataFrame(data)
    st.dataframe(df)

    # -----------------------------
    # ANALYSIS
    # -----------------------------
    st.subheader("📊 Sprint Analysis")
    assignee_stats = df.groupby("Assignee")[["Original Estimate (h)", "Time Spent (h)"]].sum()
    st.write("### Workload per Assignee")
    st.dataframe(assignee_stats)

    total_issues = len(df)
    done_issues = len(df[df["Status"].str.lower() == "done"])
    not_done_issues = total_issues - done_issues
    st.write(f"✅ Done Issues: {done_issues} / {total_issues}")
    st.write(f"❌ Not Done Issues: {not_done_issues} / {total_issues}")
    st.write(f"🏆 Sprint Success Rate: {done_issues/total_issues*100:.1f}%")

    st.write("### Issue Type Distribution")
    type_counts = df["Type"].value_counts(normalize=True) * 100
    st.dataframe(type_counts.rename("Percentage"))

    total_estimate = df["Original Estimate (h)"].sum()
    total_spent = df["Time Spent (h)"].sum()
    st.write(f"⚡ Total Estimated Hours: {total_estimate:.1f}h")
    st.write(f"⏱ Total Time Spent: {total_spent:.1f}h")

    # -----------------------------
    # AI Sprint Analysis
    st.subheader("🤖 AI Sprint Insights")
    summary_text = f"""
Sprint Analysis for project '{selected_project}', sprint '{selected_sprint}':

Total Issues: {total_issues}
Done Issues: {done_issues}
Not Done Issues: {not_done_issues}
Total Estimated Hours: {total_estimate:.1f}
Total Time Spent: {total_spent:.1f}

Workload per Assignee:
{assignee_stats.to_dict()}

Issue Type Distribution:
{type_counts.to_dict()}
"""
    openai.api_key = "open ai token"
    try:
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a Jira Sprint analyst."},
                {"role": "user", "content": f"Provide insights and suggestions based on this sprint data:\n{summary_text}"}
            ],
            max_tokens=200
        )
        ai_output = response['choices'][0]['message']['content']
        st.markdown(ai_output)
    except Exception as e:
        st.error(f"AI analysis failed: {e}")
