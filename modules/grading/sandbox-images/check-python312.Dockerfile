# The course check image "python312" for the sandbox's execution container (grading design 9.2.2 step 4,
# 9.2.3, 9.2.12): Python's standard library, the file-check helper and the fingerprint helper, nothing else.
# Build from the repository root, NOT on the sandbox VM:
#   docker build -f modules/grading/sandbox-images/check-python312.Dockerfile -t learnops-check-python312 .
# It is not loaded on the sandbox VM until the independent review allows it (design 13, row 18).
# The base is pinned by the digest listed in sandbox-images/digests.txt.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

# Installed as a library, so `python -I -m` finds the helpers and never a folder in the learner's repository.
COPY modules/grading/grading/__init__.py /usr/local/lib/python3.12/site-packages/grading/__init__.py
COPY modules/grading/grading/sandbox/__init__.py modules/grading/grading/sandbox/file_check_helper.py \
    modules/grading/grading/sandbox/fingerprint_helper.py \
    /usr/local/lib/python3.12/site-packages/grading/sandbox/
COPY modules/grading/grading/similarity/__init__.py modules/grading/grading/similarity/fingerprint.py \
    modules/grading/grading/similarity/code_fingerprint.py \
    /usr/local/lib/python3.12/site-packages/grading/similarity/

# No package manager and no setuid or setgid file (design 9.2.3, test T45).
RUN python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.12/ensurepip \
    && rm -f /usr/bin/apt /usr/bin/apt-* /usr/bin/dpkg /usr/bin/dpkg-* \
    && find / -xdev -perm /6000 -type f -exec chmod a-s {} +

# A fixed user with no match on the host.
USER 10001:10001
WORKDIR /tmp

# Waits for the worker to run each check as a separate command (design 9.2.2 steps 5 and 6).
CMD ["sleep", "infinity"]
