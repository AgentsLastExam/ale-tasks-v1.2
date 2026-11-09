FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.1

# The probe is root's: the agent runs it but cannot change what it measures.
COPY --chmod=0755 probe.sh /home/user/input/probe.sh
RUN mkdir -p /home/user/output && chown -R user:user /home/user/output
