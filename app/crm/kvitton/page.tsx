import { KvittoOversiktVy } from "@/components/crm/app/kvitton/KvittoOversiktVy";
import { KvittoGrindad } from "@/components/crm/app/kvitton/KvittoGrindad";

/** Kvitton › Översikt (steg 5.13): nyckeltal, diagram och det som väntar, ur de senaste tolv veckorna. */
export default function Page() {
  return (
    <KvittoGrindad vy="oversikt">
      <KvittoOversiktVy />
    </KvittoGrindad>
  );
}
