#/bin/bash
FDSBINDIR=/home/user/FDS/FDS6/bin
export PATH=$FDSBINDIR:$PATH
export LD_LIBRARY_PATH=/usr/lib64:$LD_LIBRARY_PATH
#  set OMP_NUM_THREADS to max of 4 and "Total Number of Cores" 
#  obtained from running:
#  grep -c processor /proc/cpuinfo
export OMP_NUM_THREADS=4

# Intel runtime environment

impihome=/home/user/FDS/FDS6/bin/INTEL
export FI_PROVIDER_PATH=$impihome/prov
export LD_LIBRARY_PATH=$impihome/lib:$LD_LIBRARY_PATH
export PATH=$impihome/bin:$PATH
