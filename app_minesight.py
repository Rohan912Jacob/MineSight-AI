"""MineSight AI • Streamlit entry point."""
import streamlit as st

st.set_page_config(
    page_title="MineSight AI",
    page_icon="⛏️",
    layout="wide",
    initial_sidebar_state="auto",
)

from src.minesight_workspace import render

render()
