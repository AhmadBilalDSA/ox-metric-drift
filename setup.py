from setuptools import setup, find_packages

setup(
    name="ox-metric-drift",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "duckdb>=0.9.0",
        "polars>=0.20.0",
        "rich>=13.0.0",
        "click>=8.0.0",
        "pyarrow>=14.0.0"
    ],
    entry_points={
        "console_scripts": [
            "ox-drift=ox_drift.cli:main",
        ],
    },
)