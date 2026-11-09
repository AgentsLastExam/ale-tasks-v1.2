FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.1

# Setup leaves the verifier's copy of each episode's token here, out of the agent's reach.
RUN install -d -m 0700 /opt/ale-task

RUN mkdir -p /home/user/output && chown -R user:user /home/user/output
