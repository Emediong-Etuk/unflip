import { driver, type DriveStep } from "driver.js";

const STEPS: { at: string; title: string; description: string }[] = [
  { at: "headline", title: "The number that matters", description: "How many answers changed when Adaptive Data rewrote this file, and how many were repaired or put back to your original." },
  { at: "row", title: "One changed row", description: "Your original answer is beside the new one. The difference is marked." },
  { at: "caught", title: "How it was caught", description: "Plain code compared the protected part of both answers. Two AI judges only see rows that code cannot settle, and an investigator then picks its own tools to prove them wrong." },
  { at: "repaired", title: "How it was repaired", description: "The protected answer was put back and checked again by code and by both judges. No AI can approve its own work." },
  { at: "agents", title: "What the agents did", description: "Every AI call is counted here, with its model, time and outcome." },
  { at: "verify", title: "Check it yourself", description: "The bundle includes verify.py. It re-checks every row on your computer, with no network and no key." },
];

export function tour() {
  document.querySelectorAll<HTMLDetailsElement>("[data-tour-open]").forEach((d) => { d.open = true; });
  const steps: DriveStep[] = STEPS.filter((s) => document.querySelector(`[data-tour="${s.at}"]`))
    .map((s) => ({ element: `[data-tour="${s.at}"]`, popover: { title: s.title, description: s.description } }));
  driver({ steps, showProgress: true, animate: !matchMedia("(prefers-reduced-motion: reduce)").matches, nextBtnText: "Next", prevBtnText: "Back", doneBtnText: "Finish",
    progressText: "{{current}} of {{total}}", stagePadding: 6, stageRadius: 12 }).drive();
}
