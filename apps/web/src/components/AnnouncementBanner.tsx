"use client";

import { useSettings } from "@/context/SettingsContext";

export default function AnnouncementBanner() {
  const { settings } = useSettings();
  const text = settings.bannerText.trim();
  if (!settings.bannerEnabled || !text) return null;
  return <aside className="announcement-banner" aria-label="Announcement">
    <p className="sr-only">{text}</p>
    <div className="announcement-track" aria-hidden="true">
      {[0, 1].map(copy => <div key={copy} className="announcement-copy">{[0, 1, 2].map(item => <span key={item}>{text}</span>)}</div>)}
    </div>
  </aside>;
}
