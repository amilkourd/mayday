import Bench, { type BenchFile } from "@/components/Bench";
import data from "@/data/bench.json";

export const metadata = { title: "Fireground Bench · Mayday" };

export default function Page() {
  return <Bench data={data as unknown as BenchFile} />;
}
