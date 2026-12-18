import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { PendingJob } from "../../api/endpoints/saves";
import { useGameStore } from "../../store/gameStore";

export function useCampaigns(open: boolean, settling: boolean, count: number) {
  const [jobs, setJobs] = useState<PendingJob[]>([]);
  const [notice, setNotice] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    if (!open) {
      setNotice("");
      return;
    }
    if (working || settling) return;
    let active = true;
    api.pendingJobs().then((result) => {
      if (active) setJobs(result);
    }).catch(() => {
      if (active) setNotice("无法读取待办，请重新打开书架。");
    });
    return () => { active = false; };
  }, [open, working, settling, count]);

  async function manage(action: () => Promise<string>) {
    setWorking(true);
    setNotice("");
    try {
      setNotice(await action());
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "存档操作失败");
    } finally {
      setWorking(false);
    }
  }

  const download = (id: number) => manage(async () => {
    const blob = await api.exportSave(id);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "斗罗手记-" + id + "-" + Date.now() + ".json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    return "已请求下载备份，请妥善保管剧情与隐藏信息。";
  });

  const upload = (file: File) => manage(async () => {
    await useGameStore.getState().importSave(file);
    return "已导入为独立副本，原存档保留。";
  });

  const resume = (job: PendingJob) => manage(async () => {
    const result = await api.resumeJob(job);
    const store = useGameStore.getState();
    if (store.currentSaveId === job.save_id) await store.selectSave(job.save_id);
    return result.warnings.join(" ") || "已补办本回合的后续任务。";
  });

  return { working, jobs, notice, download, upload, resume };
}
