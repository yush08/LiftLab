"""LiftLab HTTP API: a thin FastAPI layer over the liftlab engine and the
DuckDB warehouse. It owns no analytics of its own — heavy results are read from
pre-computed marts, and cheap results (power, MDE, ROI, registration) are
computed live by calling liftlab.* directly.
"""
