"""The Streamlit dashboard: run the simulation, assess a pasted story and browse the book in a browser.

It is a client of the composition root (``credsim.app``), like the CLI. It imports no adapter, no
LangGraph and no LangChain; Streamlit is imported only here (the architecture feature checks both).
"""
