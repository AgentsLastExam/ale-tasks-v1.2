FROM ghcr.io/agentslastexam/container-ubuntu22-base:latest

RUN python3 -m pip install --no-cache-dir numpy==1.26.4 scipy==1.12.0
COPY problem_spec.md /home/user/task/problem_spec.md
COPY python.sh /home/user/task/python.sh
RUN chmod 755 /home/user/task/python.sh && chown -R user:user /home/user/task
