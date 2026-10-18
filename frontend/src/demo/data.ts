import type { DemoRole, DemoState, Page } from "./types";

export const presentationDate = "19 October 2026";

export function initialState(): DemoState {
  return {
    notice: "",
    hasError: false,
    orders: [
      {
        id: "WO-1046",
        po: "PO-TEC-2618",
        customer: "Techflow Industries",
        project: "Precision mounting brackets",
        quantity: 240,
        due: "2026-10-24",
        value: 186000,
        priority: "High",
        status: "In production",
        drawing: {
          filename: "TF-MB-240_Rev-B.pdf",
          revision: 2,
          note: "Approved manufacturing dimensions.",
        },
        tasks: [
          {
            id: "t1046",
            name: "Bracket fabrication · Batch A",
            quantity: 240,
            completed: 156,
          },
        ],
      },
      {
        id: "WO-1045",
        po: "PO-AXS-0924",
        customer: "Axis Manufacturing",
        project: "Conveyor support frames",
        quantity: 80,
        due: "2026-10-26",
        value: 248000,
        priority: "Normal",
        status: "Pending approval",
        drawing: {
          filename: "AX-Conveyor-Frame_Rev-A.pdf",
          revision: 1,
          note: "Frame assembly and weld locations ready for review.",
        },
        tasks: [],
      },
      {
        id: "WO-1044",
        po: "PO-NVX-4012",
        customer: "Novex Automation",
        project: "Control panel enclosures",
        quantity: 120,
        due: "2026-10-28",
        value: 342000,
        priority: "Normal",
        status: "Awaiting drawing",
        tasks: [],
      },
      {
        id: "WO-1043",
        po: "PO-ATL-1830",
        customer: "Atlas Engineering",
        project: "Stainless steel base plates",
        quantity: 200,
        due: "2026-10-22",
        value: 164000,
        priority: "High",
        status: "Ready for production",
        drawing: {
          filename: "AT-Base-Plate_Rev-C.pdf",
          revision: 3,
          note: "Laser cutting profile approved.",
        },
        tasks: [],
      },
      {
        id: "WO-1042",
        po: "PO-PRM-5520",
        customer: "Prime Process Systems",
        project: "Pump skid assemblies",
        quantity: 40,
        due: "2026-10-21",
        value: 520000,
        priority: "Normal",
        status: "Completed",
        drawing: {
          filename: "PRM-Skid_Rev-A.pdf",
          revision: 1,
          note: "Final assembly drawing.",
        },
        tasks: [
          {
            id: "t1042",
            name: "Final assemblies",
            quantity: 40,
            completed: 40,
          },
        ],
      },
      {
        id: "WO-1041",
        po: "PO-ELV-2106",
        customer: "Elevate Infrastructure",
        project: "Structural connection cleats",
        quantity: 320,
        due: "2026-10-30",
        value: 224000,
        priority: "Normal",
        status: "Drawing rejected",
        drawing: {
          filename: "EL-Cleat_Rev-A.pdf",
          revision: 1,
          note: "Connection detail submitted.",
          rejection: "Please clarify the hole spacing and material thickness.",
        },
        tasks: [],
      },
    ],
    activity: [
      {
        id: "a1",
        role: "Supervisor",
        title: "Production update recorded",
        detail: "WO-1046 · 156 of 240 brackets completed",
        time: "10:42",
      },
      {
        id: "a2",
        role: "Designer",
        title: "Drawing submitted for approval",
        detail: "WO-1045 · Conveyor support frames · Revision 1",
        time: "10:15",
      },
      {
        id: "a3",
        role: "Admin",
        title: "Drawing approved",
        detail: "WO-1043 · Base plates released to production",
        time: "09:48",
      },
      {
        id: "a4",
        role: "Accountant",
        title: "Customer PO received",
        detail: "WO-1044 · Novex Automation · 120 enclosures",
        time: "09:20",
      },
    ],
  };
}

export const roleInfo: Record<
  DemoRole,
  {
    name: string;
    initials: string;
    title: string;
    intro: string;
    action: string;
    page: Page;
  }
> = {
  Admin: {
    name: "Arjun Menon",
    initials: "AM",
    title: "Your operations, at a glance.",
    intro: "A clear view of every order, decision, and production milestone.",
    action: "Review drawings",
    page: "Drawing studio",
  },
  Accountant: {
    name: "Priya Nair",
    initials: "PN",
    title: "Every great project starts here.",
    intro: "Bring customer commitments into one connected production workflow.",
    action: "Create PO & work order",
    page: "Customer POs",
  },
  Designer: {
    name: "Kavya Raman",
    initials: "KR",
    title: "Turn ideas into production-ready plans.",
    intro: "Submit drawings, resolve feedback, and keep every revision moving.",
    action: "Open drawing studio",
    page: "Drawing studio",
  },
  Supervisor: {
    name: "Vikram Rao",
    initials: "VR",
    title: "Keep the shop floor moving.",
    intro:
      "Plan production batches and turn completed units into visible progress.",
    action: "Manage production",
    page: "Production",
  },
};
