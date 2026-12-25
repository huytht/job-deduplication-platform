FROM rocker/r-ver:4.4.3 AS analysis
ENV TINIX_CRAN=https://packagemanager.posit.co/cran/__linux__/jammy/2025-07-01
RUN Rscript --vanilla -e 'options(repos=c(CRAN=Sys.getenv("TINIX_CRAN"))); install.packages(c("ggplot2", "irr", "renv")); stopifnot(all(vapply(c("ggplot2", "irr", "renv"), requireNamespace, logical(1), quietly=TRUE)))'
WORKDIR /work

FROM analysis AS web
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/tinix-web \
    && /opt/tinix-web/bin/pip install --no-cache-dir fastapi==0.115.12 uvicorn==0.34.3 pymongo==4.11.3 redis==5.2.1
ENV PATH="/opt/tinix-web/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
