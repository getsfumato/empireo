import type { LegalTexts } from "@/lib/legal";

/** The English and Spanish texts say the same, section by section; a test compares their shape. */
export const en: LegalTexts = {
  terms: {
    title: "Terms of service",
    lede: "What you can expect from Empireo and what Empireo expects from you.",
    sections: [
      {
        title: "Who we are",
        body: ["Empireo is operated by {company}, {address}. In this text, “we” and “Empireo” mean that company, and “you” means the person or organization that uses the service.", "By creating an account or using the service you accept these terms. If you use it for an organization, you confirm that you may accept them on its behalf."],
      },
      {
        title: "Your account",
        body: [
          "You must be at least 18 years old.",
          "Your handle is permanent: repositories and signatures refer to it. It is not given to anybody else, even after you close the account.",
          "You are responsible for what is done with your access tokens and your keys. Remove a token as soon as you think somebody else has it. We never ask for a private key.",
        ],
      },
      {
        title: "Your content",
        body: [
          "What you publish is yours. You allow us to store it, copy it between our servers, process it and show it, only as far as running the service requires.",
          "A public brain can be read and copied by anyone, with no account. A private brain can be read by the members of its project. Making a brain private stops new copies, not the ones already made.",
          "You confirm that you have the right to publish what you publish, including any personal data it contains.",
        ],
      },
      {
        title: "Signatures and verdicts",
        body: ["Empireo shows whether the bytes of a brain are intact and who signed it, as the protocol determines from the keys involved. That is not a statement that the content is true, useful or safe, nor an endorsement of whoever signed it."],
      },
      {
        title: "What is not allowed",
        body: [
          "You may not use Empireo to:",
          [
            "publish content that is illegal, or that infringes somebody's rights",
            "publish other people's personal data without a legal basis",
            "distribute malware, or attack or overload the service or other people",
            "get around access controls, limits or measurements",
            "impersonate a person or an organization",
          ],
          "If you believe that a public brain infringes your rights, write to {contact}. Say which brain it is, what it infringes, and how to reach you.",
        ],
      },
      {
        title: "Plans and payment",
        body: [
          "The Free plan costs nothing. The paid plans, their prices and what they include are on the pricing section of the home page and on your billing page.",
          "Payments are handled by Polar, which is the merchant of record, that is, the seller: it charges you, applies the taxes and issues the invoice under its own terms. We do not receive your card number.",
          "A subscription renews by itself every month or every year, at the price in force, until you cancel it. You can cancel at any time from your billing page, and you keep the plan until the end of the period you paid for.",
          "If a payment fails, the paid plan stops until it is settled, and the Free limits apply meanwhile.",
          "If we change the price of a plan you pay for, we tell you by email at least 30 days before it applies to you.",
          "The refund policy is part of these terms.",
        ],
      },
      {
        title: "Limits",
        body: [
          "Each plan has limits. When the Free plan is full, new uploads are refused. A paid plan can go past its storage, at the price per GB shown with it: we count it once a day, and it is charged every month, also when the plan is paid by the year. A new private brain is refused when the plan has no room for it. We do not delete what is already published because a limit was reached, and reading it goes on working.",
          "If your paid plan ends, your account moves to the Free plan and its limits.",
        ],
      },
      {
        title: "Availability and copies",
        body: ["We work to keep the service running, but we do not promise that it will be free of interruptions, and we may change or retire features. Empireo is not a backup: keep your own copy of your brains."],
      },
      {
        title: "Suspension and closing",
        body: [
          "You can close your account from its settings. If you have a subscription that renews, cancel it first. Closing is final: it ends what is left of a paid period, and deletes your projects and brains for all their members.",
          "We may suspend or close an account that breaks these terms, or when the law requires it. We tell you first and give you time to correct it, unless waiting would cause harm or the law prevents it.",
          "If we stop offering Empireo, we give you at least 30 days to download your brains and refund the part of any paid period that you could not use.",
        ],
      },
      {
        title: "Liability",
        body: [
          "The service is provided as it is, without warranties other than those the law does not allow us to exclude.",
          "As far as the law allows, we are not liable for indirect damages or for lost profits or data, and our total liability is limited to what you paid for Empireo in the 12 months before the event.",
          "Nothing here limits the rights that consumer law gives you, nor liability that cannot be limited by law.",
        ],
      },
      {
        title: "Changes to these terms",
        body: ["If we make a change that affects you, we tell you by email at least 30 days before. If you do not agree, you can close your account before it applies."],
      },
      {
        title: "Law and contact",
        body: ["These terms are governed by {law}. If you are a consumer, you keep the protection of the law and the courts of where you live.", "Write to {contact} with any question."],
      },
    ],
  },
  privacy: {
    title: "Privacy policy",
    lede: "What Empireo knows about you, what for, and what you can ask of us.",
    sections: [
      { title: "Who is responsible", body: ["{company}, {address}, decides how the personal data described here is used. For anything about it, write to {contact}."] },
      {
        title: "What we keep",
        body: [
          [
            "Your account: the identifier Clerk gives you, your email address, name, photo and GitHub user name if you have them, and your handle.",
            "What you create: projects, members, brains, proposals and the content you publish. A brain names its authors and signers.",
            "Your keys and tokens: public SSH keys, access tokens as a hash that cannot be turned back into the token, and credentials for other registries, encrypted.",
            "Use: how many bytes were downloaded, how many searches were made and how much is stored, by brain and date, and who pushed to the registry.",
            "The name, first characters and last use of each token, and the user name of each registry credential.",
            "Your subscription: plan, state and dates.",
            "Technical records of the servers, such as IP address, time and address requested, to keep the service safe and find faults.",
          ],
          "We do not receive or keep your card number, and we never ask for a private key.",
        ],
      },
      {
        title: "What for",
        body: [
          [
            "To give you the service and to charge for it: it is necessary for our contract with you.",
            "To keep it safe, prevent abuse and understand how much it is used: it is our legitimate interest.",
            "To meet legal obligations, such as accounting ones.",
          ],
          "We do not sell your data, show advertising, or use what you publish to train models.",
        ],
      },
      {
        title: "What others can see",
        body: ["Your handle, name and photo appear where you take part, and proposals on a public brain are public. A key you verified ties its signatures to your handle. A public brain can be seen and copied by anyone, with the names and signatures it contains. A private brain is seen by the members of its project."],
      },
      {
        title: "Who else handles it",
        body: [
          [
            "Clerk: accounts, sign-in and sessions. If you sign in with GitHub or Google, they take part too.",
            "Polar: payments, taxes and invoices. It receives your email address and an identifier of your account when you start to subscribe, what you type on its page and, if you go past your plan's storage, by how much each day. When an account is closed, it receives the identifier to end any subscription. Polar is responsible for that data under its own policy.",
            "{hosting}: servers and storage.",
            "GitHub, only if you import your public keys: it receives your GitHub user name.",
            "Docker Hub or the GitHub registry, only if you link a brain that lives there: they receive the credential you saved for them.",
            "{runtime}: the text of the searches, when the remote runtime answers them.",
          ],
          "Some of them are in other countries, the United States among them. When the law requires it, we use the safeguards it asks for, such as standard contractual clauses.",
          "We hand over data to an authority only when the law obliges us.",
        ],
      },
      { title: "Cookies", body: ["We use only the cookies the service needs: those Clerk sets to keep your session and protect sign-in, and one with the language of the page. There is no advertising or analytics."] },
      {
        title: "How long",
        body: [
          "We keep your data while your account is open. When you close it, your profile, projects, brains, keys, tokens and credentials are deleted from our database, except for what follows.",
          "This stays:",
          [
            "the handle and the Clerk identifier, so that nobody can take your name or reopen the account",
            "the figures of use, no longer tied to you",
            "the names of your repositories and the record of what was pushed to them, which include the handle",
            "the proposals you made on other people's brains, and your name, keys and signatures inside brains of other people",
            "the stored files of your brains, which nobody can reach through the service, until one of the registry's cleanups erases them, and later from its backups",
            "invoices, which Polar keeps for as long as the law requires",
          ],
          "Copies that other people already downloaded are outside our control.",
        ],
      },
      {
        title: "Your rights",
        body: [
          "Depending on where you live, you can ask to see your data, correct it, delete it, receive a copy of it, or object to a use of it. Write to {contact}: we answer within 30 days. We may ask you to prove that the account is yours.",
          "You can also complain to the data protection authority of your country.",
        ],
      },
      { title: "Security", body: ["Connections are encrypted, credentials are kept encrypted or as hashes, and each access to the registry uses a permit that lasts a minute. If a breach affects your data, we tell you and the authorities as the law requires."] },
      { title: "Minors", body: ["Empireo is not for people under 18, and we do not knowingly keep their data."] },
      { title: "Changes", body: ["If we change this policy in a way that affects you, we tell you by email before it applies."] },
    ],
  },
  refunds: {
    title: "Refund policy",
    lede: "When we return your money, and how to ask for it.",
    sections: [
      {
        title: "The first 14 days",
        body: ["If you are not satisfied with your first payment for a plan, ask for a refund within 14 days of it and we return all of it. You do not have to give a reason.", "The same applies to each yearly renewal, within 14 days of the charge."],
      },
      {
        title: "After that",
        body: ["You can cancel at any time. The subscription does not renew and you keep the plan until the end of the period, when storage over the plan is charged for the last time. We do not return the rest of a period that has started, except in the cases below."],
      },
      {
        title: "Always",
        body: ["We also return your money if:", ["you were charged twice, or by mistake", "the service failed for a long time through our fault: we return the part of the period you could not use", "we stop offering the plan before the period you paid for ends", "the law where you live gives you that right"]],
      },
      {
        title: "How to ask",
        body: [
          "Write to {contact} from the address of your account, with the date of the charge or the invoice number. We answer within 5 working days.",
          "Polar, which is the seller, makes the refund to the same payment method, with its taxes. Your bank may take several days to show it.",
          "When we refund a period in full, the plan ends and your account moves to Free. Nothing is deleted, but the Free limits apply to what is new.",
        ],
      },
      { title: "Your rights as a consumer", body: ["This policy adds to the rights the law gives you, including any right to withdraw from a purchase made at a distance. It does not replace them."] },
    ],
  },
};
