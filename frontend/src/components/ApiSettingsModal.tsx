"use client";

import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Eye,
  EyeOff,
  ExternalLink,
  KeyRound,
  Loader2,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  type GeminiModelOption,
  type KeyStorageMode,
  type QuotaStatus,
  fetchGeminiModels,
  fetchQuotaStatus,
} from "@/lib/api";

interface ApiSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  quota: QuotaStatus | null;
  geminiApiKey: string;
  geminiModel: string;
  byokStorage: KeyStorageMode;
  ownerKey: string;
  onSaveByok: (key: string, model: string, storage: KeyStorageMode) => void;
  onRemoveByok: () => void;
  onSaveOwnerKey: (ownerKey: string) => void;
  onQuotaRefresh: (q: QuotaStatus) => void;
}

function formatResetTime(seconds: number): string {
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  return `${hrs.toLocaleString("fa-IR")}:${String(mins).padStart(2, "0")}`;
}

export function ApiSettingsModal({
  isOpen,
  onClose,
  quota,
  geminiApiKey,
  geminiModel,
  byokStorage,
  ownerKey,
  onSaveByok,
  onRemoveByok,
  onSaveOwnerKey,
  onQuotaRefresh,
}: ApiSettingsModalProps) {
  const [tab, setTab] = useState<"byok" | "owner">("byok");
  const [keyInput, setKeyInput] = useState(geminiApiKey);
  const [showKey, setShowKey] = useState(false);
  const [storageMode, setStorageMode] = useState<KeyStorageMode>(byokStorage);
  const [selectedModel, setSelectedModel] = useState(geminiModel);
  const [models, setModels] = useState<GeminiModelOption[]>([]);
  const [loadingModels, setLoadingModels] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err" | "warn"; text: string } | null>(
    null
  );

  const [ownerInput, setOwnerInput] = useState(ownerKey);
  const [showOwnerKey, setShowOwnerKey] = useState(false);
  const [checkingOwner, setCheckingOwner] = useState(false);
  const [ownerFeedback, setOwnerFeedback] = useState<{
    type: "ok" | "err";
    text: string;
  } | null>(null);

  const keyInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    setKeyInput(geminiApiKey);
    setStorageMode(byokStorage);
    setSelectedModel(geminiModel);
    setOwnerInput(ownerKey);
    setFeedback(null);
    setOwnerFeedback(null);
    setShowKey(false);
    setShowOwnerKey(false);

    setLoadingModels(true);
    fetchGeminiModels(geminiApiKey || undefined)
      .then((res) => {
        setModels(res.models);
        if (!geminiModel && res.default_model) {
          setSelectedModel(res.default_model);
        }
      })
      .catch(() => {
        /* Fallback handled gracefully */
      })
      .finally(() => setLoadingModels(false));

    const timer = setTimeout(() => keyInputRef.current?.focus(), 60);
    return () => clearTimeout(timer);
  }, [isOpen, geminiApiKey, geminiModel, byokStorage, ownerKey]);

  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleLoadLiveModels = async () => {
    const trimmed = keyInput.trim();
    setLoadingModels(true);
    setFeedback(null);
    try {
      const res = await fetchGeminiModels(trimmed || undefined);
      setModels(res.models);
      if (res.models.length > 0 && !res.models.some((m) => m.id === selectedModel)) {
        setSelectedModel(res.default_model || res.models[0].id);
      }
      setFeedback({
        type: "ok",
        text: trimmed
          ? `کلید معتبر است ✓ (${res.models.length.toLocaleString("fa-IR")} مدل در دسترس دریافت شد)`
          : `${res.models.length.toLocaleString("fa-IR")} مدل از سرور دریافت شد.`,
      });
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof Error ? err.message : "خطا در اعتبارسنجی کلید Gemini.",
      });
    } finally {
      setLoadingModels(false);
    }
  };

  const handleSaveByok = async () => {
    const trimmed = keyInput.trim();
    if (!trimmed) {
      setFeedback({
        type: "err",
        text: "لطفاً کلید Gemini API را وارد کنید یا از دکمه «حذف کلید» استفاده کنید.",
      });
      return;
    }

    setLoadingModels(true);
    setFeedback(null);
    try {
      const res = await fetchGeminiModels(trimmed);
      setModels(res.models);
      const chosenModel =
        selectedModel && res.models.some((m) => m.id === selectedModel)
          ? selectedModel
          : res.default_model || res.models[0]?.id || "gemini-2.5-flash";

      onSaveByok(trimmed, chosenModel, storageMode);
      const q = await fetchQuotaStatus({ geminiApiKey: trimmed, ownerKey });
      onQuotaRefresh(q);
      setFeedback({ type: "ok", text: "کلید شخصی با موفقیت اعتبارسنجی و فعال شد ✓" });
      setTimeout(() => onClose(), 550);
    } catch (err) {
      setFeedback({
        type: "err",
        text: err instanceof Error ? err.message : "کلید واردشده معتبر نیست.",
      });
    } finally {
      setLoadingModels(false);
    }
  };

  const handleVerifyOwner = async () => {
    const trimmed = ownerInput.trim();
    if (!trimmed) {
      onSaveOwnerKey("");
      const q = await fetchQuotaStatus({ geminiApiKey });
      onQuotaRefresh(q);
      setOwnerFeedback({ type: "ok", text: "حالت مالک غیرفعال شد." });
      return;
    }
    setCheckingOwner(true);
    setOwnerFeedback(null);
    try {
      const q = await fetchQuotaStatus({ geminiApiKey, ownerKey: trimmed });
      if (q.owner_valid) {
        onSaveOwnerKey(trimmed);
        onQuotaRefresh(q);
        setOwnerFeedback({ type: "ok", text: "دسترسی نامحدود مالک فعال شد ✓" });
        setTimeout(() => onClose(), 550);
      } else {
        setOwnerFeedback({ type: "err", text: "کلید ادمین (ADMIN_API_KEY) نادرست است." });
      }
    } catch {
      setOwnerFeedback({ type: "err", text: "خطا در ارتباط با سرور برای بررسی کلید." });
    } finally {
      setCheckingOwner(false);
    }
  };

  const limit = quota?.limit ?? 20;
  const remaining = quota?.remaining ?? limit;
  const pct =
    quota?.mode === "owner" || quota?.mode === "byok"
      ? 100
      : Math.max(0, Math.min(100, Math.round((remaining / Math.max(1, limit)) * 100)));

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div
        onClick={onClose}
        className="fixed inset-0 bg-[var(--backdrop-bg)] backdrop-blur-sm"
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="api-modal-title"
        className="relative z-10 w-full max-w-md rounded-2xl bg-surface border border-subtle overflow-hidden shadow-2xl"
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-subtle flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-[var(--accent-soft)] border border-[var(--accent-border)] text-accent flex items-center justify-center shrink-0">
              <KeyRound className="w-4 h-4" />
            </div>
            <div>
              <h3 id="api-modal-title" className="text-sm font-bold text-main">
                سهمیه مصرف و کلید Gemini API
              </h3>
              <p className="text-[11px] text-muted">
                سهمیه رایگان سرور، کلید شخصی (BYOK) یا دسترسی مالک
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="btn-ghost p-1.5 rounded-lg"
            title="بستن (Esc)"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Mode Tabs */}
        <div className="px-5 pt-3 flex gap-2 border-b border-subtle bg-elevated/40 text-xs">
          <button
            type="button"
            onClick={() => setTab("byok")}
            className={`pb-2.5 px-2 font-semibold border-b-2 transition ${
              tab === "byok"
                ? "border-[var(--accent)] text-accent"
                : "border-transparent text-muted hover:text-main"
            }`}
          >
            کلید شخصی Gemini
          </button>
          <button
            type="button"
            onClick={() => setTab("owner")}
            className={`pb-2.5 px-2 font-semibold border-b-2 transition ${
              tab === "owner"
                ? "border-[var(--accent)] text-accent"
                : "border-transparent text-muted hover:text-main"
            }`}
          >
            دسترسی مالک (Owner)
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
          {/* Quota Summary */}
          <div className="rounded-xl bg-elevated border border-subtle p-3.5 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-main">وضعیت فعلی</span>
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                  quota?.mode === "owner" || quota?.mode === "byok"
                    ? "verified-pill"
                    : remaining === 0
                    ? "warn-pill"
                    : "bg-[var(--accent-soft)] text-accent"
                }`}
              >
                {quota?.mode === "owner"
                  ? "دسترسی نامحدود مالک"
                  : quota?.mode === "byok"
                  ? "کلید شخصی فعال (نامحدود)"
                  : remaining === 0
                  ? "سهمیه روزانه تمام شد"
                  : "سهمیه رایگان سرور"}
              </span>
            </div>

            <div className="w-full h-1.5 rounded-full quota-bar-track overflow-hidden">
              <div
                className="h-full rounded-full quota-bar-fill"
                style={{
                  width: `${pct}%`,
                  backgroundColor:
                    quota?.mode === "owner" || quota?.mode === "byok"
                      ? "var(--status-ok)"
                      : remaining === 0
                      ? "var(--danger-text)"
                      : "var(--accent)",
                }}
              />
            </div>

            <div className="flex items-center justify-between text-[11px] text-muted">
              <span>
                {quota?.mode === "owner"
                  ? "درخواست‌ها با کلید سرور بدون محدودیت ارسال می‌شوند"
                  : quota?.mode === "byok"
                  ? "درخواست‌ها با کلید Gemini شخصی شما ارسال می‌شوند"
                  : `${remaining.toLocaleString("fa-IR")} از ${limit.toLocaleString("fa-IR")} سوال باقی‌مانده`}
              </span>
              {quota && quota.mode === "free" && (
                <span>بازنشانی: {formatResetTime(quota.reset_in_seconds)}</span>
              )}
            </div>
          </div>

          {tab === "byok" ? (
            <>
              {/* Key Input */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label htmlFor="gemini-key-input" className="text-xs font-semibold text-main">
                    کلید شخصی Gemini API
                  </label>
                  <a
                    href="https://aistudio.google.com/apikey"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[11px] text-accent hover:underline flex items-center gap-1"
                  >
                    دریافت کلید از AI Studio
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>

                <div className="input-box rounded-xl flex items-center px-3 py-2 gap-2" dir="ltr">
                  <input
                    ref={keyInputRef}
                    id="gemini-key-input"
                    type={showKey ? "text" : "password"}
                    autoComplete="off"
                    spellCheck={false}
                    value={keyInput}
                    onChange={(e) => setKeyInput(e.target.value)}
                    placeholder="AIzaSy..."
                    className="flex-1 bg-transparent outline-none font-mono text-xs text-main"
                  />
                  <button
                    type="button"
                    onClick={() => setShowKey((s) => !s)}
                    className="btn-ghost p-1 rounded-md"
                    title="نمایش/مخفی کردن کلید"
                  >
                    {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>

                <div className="flex items-center justify-between gap-2 pt-1">
                  <button
                    type="button"
                    onClick={handleLoadLiveModels}
                    disabled={loadingModels}
                    className="text-[11px] text-accent hover:underline flex items-center gap-1"
                  >
                    {loadingModels ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <RefreshCw className="w-3 h-3" />
                    )}
                    بررسی کلید و دریافت لیست زنده مدل‌ها از Gemini
                  </button>
                </div>

                {feedback && (
                  <p
                    className="text-[11px] leading-5"
                    style={{
                      color:
                        feedback.type === "ok"
                          ? "var(--verified-text)"
                          : feedback.type === "warn"
                          ? "var(--warn-text)"
                          : "var(--danger-text)",
                    }}
                  >
                    {feedback.text}
                  </p>
                )}
              </div>

              {/* Dynamic Model Selector */}
              <div className="space-y-1.5">
                <label htmlFor="gemini-model-select" className="text-xs font-semibold text-main block">
                  انتخاب مدل Gemini (به‌روزشده از API)
                </label>
                <select
                  id="gemini-model-select"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  dir="ltr"
                  className="w-full input-box rounded-xl px-3 py-2 text-xs font-mono text-main outline-none"
                >
                  {models.length === 0 ? (
                    <option value={selectedModel || "gemini-2.5-flash"}>
                      {selectedModel || "gemini-2.5-flash"}
                    </option>
                  ) : (
                    models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.id}
                        {m.display_name && m.display_name !== m.id
                          ? ` — ${m.display_name}`
                          : ""}
                      </option>
                    ))
                  )}
                </select>
              </div>

              {/* Storage preference */}
              <div className="space-y-1.5">
                <span className="text-xs font-semibold text-main block">نحوه نگهداری کلید در مرورگر</span>
                <div className="grid grid-cols-2 gap-2 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setStorageMode("local")}
                    className={`chip rounded-xl p-2 text-center ${
                      storageMode === "local" ? "active" : ""
                    }`}
                  >
                    ذخیره دائمی (localStorage)
                  </button>
                  <button
                    type="button"
                    onClick={() => setStorageMode("session")}
                    className={`chip rounded-xl p-2 text-center ${
                      storageMode === "session" ? "active" : ""
                    }`}
                  >
                    فقط همین نشست (session)
                  </button>
                </div>
              </div>

              <div className="rounded-xl bg-elevated border border-subtle p-3 flex items-start gap-2 text-[11px] text-muted leading-5">
                <ShieldCheck className="w-4 h-4 text-accent shrink-0 mt-0.5" />
                <span>
                  کلید شما هرگز در دیتابیس یا لاگ سرور ذخیره نمی‌شود و فقط در هدر درخواست به API ارسال می‌گردد.
                </span>
              </div>
            </>
          ) : (
            /* Owner Tab */
            <div className="space-y-3">
              <p className="text-xs text-secondary leading-6">
                اگر مالک سرور هستید، با وارد کردن <span className="font-mono text-accent" dir="ltr">ADMIN_API_KEY</span> می‌توانید بدون محدودیت سهمیه روزانه از کلید سرور استفاده کنید.
              </p>

              <div className="input-box rounded-xl flex items-center px-3 py-2 gap-2" dir="ltr">
                <input
                  type={showOwnerKey ? "text" : "password"}
                  value={ownerInput}
                  onChange={(e) => setOwnerInput(e.target.value)}
                  placeholder="ADMIN_API_KEY..."
                  className="flex-1 bg-transparent outline-none font-mono text-xs text-main"
                />
                <button
                  type="button"
                  onClick={() => setShowOwnerKey((s) => !s)}
                  className="btn-ghost p-1 rounded-md"
                >
                  {showOwnerKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>

              {ownerFeedback && (
                <p
                  className="text-[11px] flex items-center gap-1"
                  style={{
                    color:
                      ownerFeedback.type === "ok"
                        ? "var(--verified-text)"
                        : "var(--danger-text)",
                  }}
                >
                  {ownerFeedback.type === "ok" && <CheckCircle2 className="w-3.5 h-3.5" />}
                  {ownerFeedback.text}
                </p>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-5 py-3.5 border-t border-subtle bg-elevated/50 flex items-center justify-between gap-2">
          {tab === "byok" ? (
            <>
              {geminiApiKey ? (
                <button
                  type="button"
                  onClick={() => {
                    onRemoveByok();
                    onClose();
                  }}
                  className="btn-danger px-3 py-2 rounded-xl text-xs font-semibold"
                >
                  حذف کلید
                </button>
              ) : (
                <span />
              )}
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="btn-secondary px-3.5 py-2 rounded-xl text-xs font-medium"
                >
                  انصراف
                </button>
                <button
                  type="button"
                  onClick={handleSaveByok}
                  disabled={loadingModels}
                  className="btn-primary px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5"
                >
                  {loadingModels && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                  ذخیره و فعال‌سازی
                </button>
              </div>
            </>
          ) : (
            <div className="flex items-center gap-2 mr-auto">
              <button
                type="button"
                onClick={onClose}
                className="btn-secondary px-3.5 py-2 rounded-xl text-xs font-medium"
              >
                بستن
              </button>
              <button
                type="button"
                onClick={handleVerifyOwner}
                disabled={checkingOwner}
                className="btn-primary px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5"
              >
                {checkingOwner && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                تایید دسترسی مالک
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
