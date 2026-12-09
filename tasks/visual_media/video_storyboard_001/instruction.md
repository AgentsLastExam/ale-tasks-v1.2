The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` and ffmpeg report the host's CPUs, so size worker pools by the 4.

You are the archival assistant editor at a film-restoration studio. Before the scan-and-remaster pass on Yasuji Murata's 1931 animation begins, the restoration team needs your shot log and continuity report of the access copy, as the work order requests.

- Work order: `/media/user/data/agenthle/visual_media/video_storyboard_001/base/input/work_order.docx`
- Access copy: `/media/user/data/agenthle/visual_media/video_storyboard_001/base/input/Yasuji_Murata-_A_Wolf_is_a_Wolf_(1931).ogv`
- Log against this file's own timeline: its first frame is 00:00:00:00.
- Record only what is in the access copy.
- Deliver the log as a Word document at `/media/user/data/agenthle/visual_media/video_storyboard_001/base/output/storyboard.docx`. Any DOCX-capable workflow on the machine will do, for example LibreOffice Writer (`soffice --writer`).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
