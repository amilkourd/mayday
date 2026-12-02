"use client";
// The Mayday takeover on its own address: the exercise frozen four seconds into the call.
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useMemo } from "react";
import { reduce } from "@/lib/events";
import { EVENTS } from "@/lib/replay";
import MaydayView from "./MaydayView";

const Building3D = dynamic(() => import("./Building3D"), { ssr: false });

export default function MaydayPage() {
  const router = useRouter();
  const s = useMemo(() => reduce(EVENTS, 104.5), []);
  return (
    <main className="relative h-dvh min-h-[720px] overflow-hidden bg-ground">
      <div className="absolute inset-0">
        <Building3D incident={s} quiet />
      </div>
      <MaydayView incident={s} onClose={() => router.push("/board")} />
    </main>
  );
}
