FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update \
    && apt-get install -y --no-install-recommends bwa=0.7.17-6 samtools=1.13-4 bcftools=1.13-1 \
      fastqc=0.11.9+dfsg-5 multiqc=1.12+dfsg-1 tabix \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=user:user assets/input/ /home/user/WGS_Variant_Calling/base/input/
RUN mkdir -p /home/user/WGS_Variant_Calling/base/output \
      /media/user/data/agenthle/life_sciences/WGS_Variant_Calling \
    && ln -s /home/user/WGS_Variant_Calling/base \
      /media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base \
    && chown -R user:user /home/user/WGS_Variant_Calling
