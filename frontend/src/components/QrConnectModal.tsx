import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { QrCode, X } from "lucide-react";
import { useI18n } from "../i18n/i18n";

interface QrConnectModalProps {
  open: boolean;
  url: string;
  onClose: () => void;
}

export function QrConnectModal({ open, url, onClose }: QrConnectModalProps) {
  const { t } = useI18n();
  const [dataUrl, setDataUrl] = useState<string>("");

  useEffect(() => {
    if (!open || !url) return;
    let cancelled = false;
    QRCode.toDataURL(url, {
      width: 280,
      margin: 2,
      errorCorrectionLevel: "M",
      color: { dark: "#0f172a", light: "#ffffff" },
    })
      .then((res) => {
        if (!cancelled) setDataUrl(res);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [open, url]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-sm rounded-2xl border border-slate-700 bg-slate-900 p-5 text-slate-100 shadow-2xl"
      >
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-300">
            <QrCode className="h-4 w-4" />
            <span>{t("qrModalTitle")}</span>
          </div>
          <button
            onClick={onClose}
            aria-label={t("qrClose")}
            className="rounded-lg border border-slate-700 p-1 text-slate-400 hover:border-slate-500 hover:text-slate-200"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mx-auto flex h-64 w-64 items-center justify-center rounded-xl bg-white p-2 shadow-inner">
          {dataUrl ? (
            <img src={dataUrl} alt={url} className="h-60 w-60 rounded-lg" />
          ) : (
            <span className="text-xs text-slate-500">Generating QR...</span>
          )}
        </div>

        <p className="mt-3 text-center text-xs text-slate-300">{t("qrModalHint")}</p>

        <div className="mt-2.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-center font-mono text-xs text-sky-300 select-all">
          {url}
        </div>

        <button
          onClick={onClose}
          className="mt-4 w-full rounded-lg border border-slate-700 bg-slate-800 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
        >
          {t("qrClose")}
        </button>
      </div>
    </div>
  );
}
