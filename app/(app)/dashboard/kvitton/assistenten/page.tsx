import { AssistentVy } from "@/components/crm/app/kvitton/AssistentVy";
import { KvittoGrindad } from "@/components/crm/app/kvitton/KvittoGrindad";

/** Kvitton › Assistenten (steg 5.13): frågor om kvittona, med grundade siffror. */
export default function Page() {
  return (
    <KvittoGrindad vy="assistenten">
      <AssistentVy />
    </KvittoGrindad>
  );
}
