import streamlit as st
import requests
from requests.auth import HTTPBasicAuth

st.set_page_config(page_title="Jira Server Sprint Analyzer", page_icon="⚡")
st.title("⚡ Jira Server Sprint AI Analyzer")

jira_url = st.text_input("Jira Base URL")

auth_method = st.radio("Authentication Method", ["Username + Password", "Personal Access Token (PAT)"])

if auth_method == "Username + Password":
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")
    auth = HTTPBasicAuth(username, password)

else:
    pat = st.text_input("PAT Token (Server Token)", type="password")
    # در PAT، Username مهم نیست؛ Jira همیشه توکن را چک می‌کند
    auth = HTTPBasicAuth("pat", pat)

if st.button("Connect"):
    try:
        response = requests.get(
            f"{jira_url}/rest/api/2/project",
            auth=auth
        )

        if response.status_code == 200:
            st.success("Connected successfully!")
            projects = response.json()
            st.write(projects)

        else:
            st.error(f"Failed! Status: {response.status_code}. Body: {response.text}")

    except Exception as e:
        st.error(str(e))
