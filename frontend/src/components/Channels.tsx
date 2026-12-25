import { SendIcon } from "./icons";
import type { Channel } from "../lib/samal";
export function ChannelMark({ name }: { name: Channel }) {
  return (
    <span className={"channel-logo logo-" + name} aria-hidden="true">
      {name === "Instagram" ? (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <rect x="3" y="3" width="18" height="18" rx="5" />
          <circle cx="12" cy="12" r="4.2" />
          <circle cx="17.4" cy="6.7" r="1.2" fill="currentColor" stroke="none" />
        </svg>
      ) : name === "Telegram" ? (
        <SendIcon />
      ) : name === "Facebook" ? (
        <svg viewBox="0 0 24 24" fill="currentColor">
          <path d="M10 24V14H6v-4h4V7c0-4 2-6 6-6h3v4h-2c-2 0-2.5 1-2.5 2.5V10H19l-.8 4h-3.7v10Z" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path d="M4 17a9.4 9.4 0 1 1 3 3L2 22Z" />
          <path fill="currentColor" stroke="none" d="M7 7q-2 3 3 8t7 1l-3-2-1.5 1Q10 14 9 11l1-1-1-3Z" />
        </svg>
      )}
    </span>
  );
}
