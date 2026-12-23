"""Exercise the local registration and the real PDF without calling Ollama."""
from unittest.mock import patch
from src import company_search as cs
from src.index_manager import load_combined_index
from src.ore_scope import resolve

def run(rows,docs):
    for name,expected in [("fortescues","Fortescue"),("BHPs","BHP"),("Rio Tintos","Rio Tinto"),("FMGs","Fortescue")]:
        if cs.company_names(name+" mines",docs)!=[expected]:
            raise AssertionError(name)
    if cs.company_names("notfortescues fortescuesite",docs):
        raise AssertionError("Substring matched")
    history=[]
    prompts=["Could you give me the locations of all of fortescues mines","fortescue",
             "Where are FMG’s mines located?", "Where are Fortescue's mines?"]
    with patch.object(cs,"retrieve",side_effect=AssertionError("Unexpected fallback")):
        for prompt in prompts:
            q=resolve(prompt,history,docs)
            result=cs.ask(q,None,None,rows,docs)
            if not all(v in result["answer"] for v in ("Chichester Hub","Iron Bridge","Pilbara","complete list","p. 3")):
                raise AssertionError(result["answer"])
            history.append(dict(role="assistant",content=result["answer"],resolved_query=q))
            print("PASS",prompt)
    print(result["answer"])

if __name__=="__main__":
    _,rows=load_combined_index()
    run(rows,cs.catalogue(rows))
