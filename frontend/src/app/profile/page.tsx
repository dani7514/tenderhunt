import type { Metadata } from "next";

import ProfileView from "@/components/ProfileView";

export const metadata: Metadata = { title: "Your profile — TenderHunt" };

export default function Page() {
  return <ProfileView />;
}
