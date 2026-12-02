import Timeline from "@/components/Timeline";

export const metadata = { title: "Timeline · Mayday" };

export default async function Page({ searchParams }: { searchParams: Promise<{ [key: string]: string | string[] | undefined }> }) {
  const { e } = await searchParams;
  return <Timeline focus={typeof e === "string" ? e : null} />;
}
