# The clone-helper image for the sandbox's preparation container (grading design 9.2.2 step 3, 9.2.3).
# Build from the repository root, NOT on the sandbox VM:
#   docker build -f modules/grading/sandbox-images/clone.Dockerfile -t learnops-clone-helper .
# It is not loaded on the sandbox VM until the independent review allows it (design 13, row 18).
# The base is pinned by the digest listed in sandbox-images/digests.txt.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# Only the two packages the helper needs, at the versions pinned for the whole repository.
COPY requirements-dev.txt /tmp/requirements-dev.txt
RUN grep -E '^(dulwich|urllib3)==' /tmp/requirements-dev.txt > /tmp/clone.txt \
    && pip install --no-cache-dir --no-deps -r /tmp/clone.txt

# The helper alone: nothing else of Grading runs in a container that has a network.
COPY modules/grading/grading/__init__.py ./grading/__init__.py
COPY modules/grading/grading/sandbox/__init__.py modules/grading/grading/sandbox/clone_helper.py ./grading/sandbox/

# No package manager and no setuid or setgid file (design 9.2.3, test T45).
RUN python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.12/ensurepip /tmp/requirements-dev.txt /tmp/clone.txt \
    && rm -f /usr/bin/apt /usr/bin/apt-* /usr/bin/dpkg /usr/bin/dpkg-* \
    && find / -xdev -perm /6000 -type f -exec chmod a-s {} +

# A fixed user with no match on the host.
USER 10001:10001

ENTRYPOINT ["python", "-m", "grading.sandbox.clone_helper"]
