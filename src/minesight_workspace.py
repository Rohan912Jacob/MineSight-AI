"""Chat-first MineSight interface. Existing data, routing and chart APIs stay intact."""
from copy import deepcopy
from html import escape
from uuid import uuid4

import streamlit as st
from src import minesight_design as ui
from src.chat_welcome import welcome

PAGES = {"chat":"AI Assistant", "analytics":"Production Analytics",
         "explore":"Report Explorer", "documents":"Document Management"}
COLOURS = {"compare":"#F5A558", "share":"#43BCAF", "growth":"#A492F5", "project":"#64A2E8"}
WIDTH = ({"width":"stretch"} if tuple(map(int,st.__version__.split(".")[:2])) >= (1,52)
         else {"use_container_width":True})


@st.cache_resource(show_spinner=False)
def cached_model():
    from src.embeddings import load_model
    return load_model()


@st.cache_resource(ttl=300,show_spinner=False)
def ensure_server(model_name):
    from src.ollama_manager import ensure_ollama_running
    return ensure_ollama_running(model_name)


def navigate(page):
    st.session_state["ms_page"] = page


def clear_chat():
    st.session_state["messages"] = []
    for key in ("conversation_state","ms_request","ms_failed"):
        st.session_state.pop(key,None)


def ask_next(question=None):
    text = (question or st.session_state.get("ms_question") or "").strip()
    if text:
        st.session_state["ms_request"] = text
        st.session_state.pop("ms_failed",None)


def navigation(page):
    with st.sidebar:
        ui.brand()
        st.html('<div class="ms-side-label">Workspace</div>')
        with st.container(key="ms_nav"):
            for key, label in PAGES.items():
                st.button(label,key="ms_"+key,type="primary" if page==key else "secondary",
                          on_click=navigate,args=(key,),**WIDTH)
        st.divider()


def library(docs, metadata, state):
    st.html('<div class="ms-side-label">Indexed library</div>')
    st.html(f'<div class="ms-stats"><div><b>{len(docs):,}</b>Reports</div>'
            f'<div><b>{len(metadata):,}</b>Records</div></div>')
    lines=[]
    for d in sorted(docs.values(),key=lambda d:d["company"]):
        name, title = str(d["company"]),str(d["title"])
        initials = "".join(w[0] for w in name.split())[:2].upper() or "•"
        if name.isupper() and len(name)<=4:
            initials = name
        lines.append(f'<div class="ms-source"><i>{escape(initials)}</i>'
                     f'<div>{escape(name)}<small title="{escape(title)}">{escape(title)}</small></div></div>')
    if lines:
        st.html("<div>"+"".join(lines[:4])+"</div>")
    if len(lines)>4:
        with st.expander(f"{len(lines)-4} more reports"):
            st.html("<div>"+"".join(lines[4:])+"</div>")
    st.divider()
    with st.expander("Workspace details"):
        from src.company_search import ROUTER_VERSION
        from src.llm import MODEL_NAME
        st.caption(f"Router {ROUTER_VERSION} · Local Ollama")
        st.text(MODEL_NAME)
        st.caption("MiniLM embeddings · SQLite and hybrid retrieval")
        if state.original_question:
            st.json(dict(intent=state.intent,companies=state.companies,
                         resolved_question=state.resolved_question,
                         pending_clarification=state.pending_clarification))
    st.html('<div class="ms-local"><i></i>Local index loaded</div>')


def examples(docs):
    names = {d["company"] for d in docs.values()}
    if "BHP" in names:
        growth = ("growth","Growth ranking","Which BHP copper mine had the highest growth in FY25?")
        if "Rio Tinto" in names:
            growth = ("growth","Company ranking","Which company produced the most copper in 2025?")
        return [
            ("compare","Compare operations","Compare copper production at Escondida, Antamina and Pampa Norte in FY25."),
            ("share","Production share","What percentage of BHP’s copper production came from Escondida in FY25?"),
            growth,
            ("project","Project spending","How much is BHP spending on Jansen Stage 1?"),
        ]
    from src.chat_welcome import EXAMPLES
    items = [("compare","Report library","Which company reports do you have?")]
    for k,company in zip(("share","growth","project"), sorted(names)):
        items.append((k,company,EXAMPLES.get(company,[f"What does {company} report about production?"])[0]))
    return items


def starters(docs):
    ui.hero()
    with st.container(key="ms_first_input"):
        st.chat_input("Ask a mining question…",key="ms_question",on_submit=ask_next)
    st.html('<div class="ms-section-title">Try a question</div>')
    options=examples(docs)
    with st.container(key="ms_grid"):
        for n in range(0,len(options),2):
            for col,(key,title,text) in zip(st.columns(2),options[n:n+2]):
                col.button(f"**{title}**  \n{text}",key="ms_card_"+key,on_click=ask_next,
                           args=(text.replace("’","'"),),**WIDTH)
    st.caption("Answers use the indexed reports. Check reporting dates and ownership before comparing figures.")


def transcript(messages):
    return "\n\n".join("## "+("You" if m["role"]=="user" else "MineSight AI")+
                       "\n\n"+str(m["content"]) for m in messages)


def tools(messages):
    with st.container(key="ms_tools"):
        cols=st.columns([2.6,1,1.3,1.1] if messages else [3.6,1.3,1.1])
        cols[0].html('<div class="ms-top"><span>Workspace &nbsp; /</span> AI Assistant</div>')
        if messages:
            cols[1].download_button("Export",transcript(messages),file_name="MineSight-chat.md",
                                    mime="text/markdown",key="ms_export",**WIDTH)
        cols[-2].button("Upload files",key="ms_upload",on_click=navigate,args=("documents",),**WIDTH)
        cols[-1].button("New chat",key="ms_plus",on_click=clear_chat,**WIDTH)


def history(messages):
    for message in messages:
        with st.chat_message(message["role"]):
            if "result" in message:
                try:
                    from src.ui_components import display_assistant_response
                    display_assistant_response(message["result"])
                except Exception as exc:
                    st.markdown(message["content"])
                    st.warning("The visualisation or source panel could not be displayed.")
                    with st.expander("Rendering details"):
                        st.text(str(exc))
            else:
                st.markdown(message["content"])


def answer(question, state, messages, docs, vectors, metadata):
    from src.company_search import ask
    from src.conversation_state import resolve_conversation, update_clarification_state
    from src.llm import MODEL_NAME
    starter = welcome(question,docs,messages,state)
    if starter:
        text, shortcuts=starter
        return state, [{"role":"user","content":question,"starter":True},
                       {"role":"assistant","content":text,"shortcuts":shortcuts,"starter":True}]
    # Preserve the last good context if a model or lookup fails.
    draft=deepcopy(state)
    resolved=resolve_conversation(question,[m for m in messages if not m.get("starter")],docs,draft)
    ensure_server(MODEL_NAME)
    result=ask(resolved,cached_model(),vectors,metadata,docs)
    if not isinstance(result,dict) or not isinstance(result.get("answer"),str) or not result["answer"].strip():
        raise ValueError("The selected route returned an empty answer.")
    update_clarification_state(draft,resolved,result)
    result["response_id"]=uuid4().hex
    return draft,[{"role":"user","content":question},
                  {"role":"assistant","content":result["answer"],"result":result,"resolved_query":resolved}]


def assistant():
    ss=st.session_state
    messages=ss.setdefault("messages",[])
    tools(messages)
    try:
        from src.index_manager import load_combined_index
        from src.company_search import catalogue
        from src.conversation_state import ConversationState
        vectors,metadata=load_combined_index()
        docs=catalogue(metadata)
        if not docs:
            raise ValueError("No indexed reports were found.")
        state=ss.setdefault("conversation_state",ConversationState())
    except Exception as exc:
        ui.hero()
        st.warning("The report index is unavailable. You can still preview a PDF or manage documents.")
        st.text(str(exc))
        a,b,c=st.columns(3)
        a.button("Retry",**WIDTH)
        b.button("Preview PDF",on_click=navigate,args=("explore",),**WIDTH)
        c.button("Manage reports",on_click=navigate,args=("documents",),**WIDTH)
        if messages:
            history(messages)
        return
    with st.sidebar:
        library(docs,metadata,state)
    question=ss.pop("ms_request",None)
    failed=ss.get("ms_failed")
    if not messages and not question and not failed:
        starters(docs)
    else:
        history(messages)
    if question:
        with st.chat_message("user"):
            st.markdown(question)
        try:
            with st.spinner("Checking reports…"):
                updated,pair=answer(question,state,messages,docs,vectors,metadata)
            ss["conversation_state"]=updated
            messages.extend(pair)
        except Exception as exc:
            ss["ms_failed"]=(question,str(exc))
            ensure_server.clear()
        st.rerun()
    if failed:
        with st.chat_message("user"):
            st.markdown(failed[0])
        st.warning("I couldn’t finish this request. Check the local model or try another question.")
        with st.expander("Error details"):
            st.text(failed[1])
        st.button("Retry question",on_click=ask_next,args=(failed[0],))
    elif messages and messages[-1].get("shortcuts"):
        with st.container(key="ms_quick"):
            for i,text in enumerate(messages[-1]["shortcuts"]):
                st.button(text,key=f"starter_{len(messages)}_{i}",on_click=ask_next,args=(text,),**WIDTH)
    if messages or failed:
        st.chat_input("Ask a follow-up…",key="ms_question",on_submit=ask_next)


def render():
    page=st.session_state.get("ms_page","chat")
    if page not in PAGES:
        page="chat"
    ui.style(page,COLOURS)
    navigation(page)
    if page=="chat":
        assistant()
        return
    notes = {
        "explore": ("PDF preview", "Inspect extracted rows and export a filtered table. Use Document Management to add a report to chat."),
        "analytics": ("Production snapshot", "Select a commodity and reporting basis. Check the reporting period before comparing operations."),
        "documents": ("Report indexing", "Upload a text-based PDF to add it to search. Production Analytics uses its own structured snapshot."),
    }
    label, note = notes[page]
    with st.sidebar:
        st.html(f'<div class="ms-note"><b>{label}</b><p>{note}</p></div>')
        st.button("Return to chat",on_click=navigate,args=("chat",),key="ms_return",**WIDTH)
        st.divider()
    try:
        if page=="explore":
            from src.report_explorer import render_explorer
            ui.kicker("Report intelligence")
            render_explorer()
        elif page=="analytics":
            from src.production_dashboard import render_dashboard
            st.sidebar.html('<div class="ms-side-label">Reporting library</div>')
            ui.kicker("Structured data")
            render_dashboard()
        else:
            from src.multi_upload import render_document_manager
            with st.sidebar.expander("Indexed reports"):
                try:
                    from src.index_manager import load_combined_index
                    from src.company_search import catalogue
                    for entry in catalogue(load_combined_index()[1]).values():
                        st.text(entry["company"] + " · " + entry["title"])
                except Exception:
                    st.caption("The index is not available yet.")
            ui.kicker("Searchable library")
            with st.spinner("Preparing local indexing…"):
                model=cached_model()
            render_document_manager(model)
    except Exception as exc:
        st.error(f"{PAGES[page]} could not load. The other pages are available in the sidebar.")
        st.text(str(exc))
        st.button("Retry page")
