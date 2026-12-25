import { useCallback, useState } from "react";

const PREF_KEY = "krikbuzz_wicket_alerts";

export function useWicketNotifications() {
  const supported = typeof window !== "undefined" && "Notification" in window;
  const [enabled, setEnabled] = useState<boolean>(
    () => supported && localStorage.getItem(PREF_KEY) === "1" && Notification.permission === "granted"
  );
  const [hint, setHint] = useState<string>("");

  const toggle = useCallback(async () => {
    if (!supported) {
      setHint("Browser notifications are not supported on this device.");
      return;
    }
    if (enabled) {
      localStorage.setItem(PREF_KEY, "0");
      setEnabled(false);
      setHint("");
      return;
    }
    const permission = await Notification.requestPermission();
    if (permission === "granted") {
      localStorage.setItem(PREF_KEY, "1");
      setEnabled(true);
      setHint("");
    } else {
      setEnabled(false);
      setHint("Notification permission was denied in your browser settings.");
    }
  }, [enabled, supported]);

  const notifyWicket = useCallback(
    (title: string, body: string) => {
      if (!supported || !enabled || Notification.permission !== "granted") return;
      try {
        new Notification(title, {
          body,
          icon: "/icon.svg",
          tag: "krikbuzz-wicket",
        });
      } catch {
        // Silent fallback on restricted browsers
      }
    },
    [enabled, supported]
  );

  return { supported, enabled, hint, toggle, notifyWicket };
}
