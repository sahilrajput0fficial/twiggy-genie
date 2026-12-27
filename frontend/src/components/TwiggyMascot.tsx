export type GenieState =
  | "idle"
  | "listening"
  | "thinking"
  | "processing"
  | "success"
  | "error";

const MASCOT_SRC: Record<GenieState, string> = {
  idle: "/mascot/idle.png",
  listening: "/mascot/listening.png",
  thinking: "/mascot/thinking.png",
  processing: "/mascot/processing.png",
  success: "/mascot/success.png",
  error: "/mascot/error.png",
};

interface TwiggyMascotProps {
  state?: GenieState;
  size?: number;
  className?: string;
}

export function TwiggyMascot({
  state = "idle",
  size = 44,
  className = "",
}: TwiggyMascotProps) {
  const isFloatingFast = state === "thinking" || state === "processing";
  const wrapperClass = [
    "inline-flex shrink-0 items-center justify-center select-none",
    state === "error"
      ? ""
      : isFloatingFast
        ? "genie-float-active"
        : "genie-float",
    state === "processing" ? "genie-pulse-glow" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <span
      className={wrapperClass}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <img
        src={MASCOT_SRC[state]}
        alt=""
        width={size}
        height={size}
        draggable={false}
        className="h-full w-full object-contain"
      />
    </span>
  );
}
