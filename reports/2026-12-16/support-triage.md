# Support triage: Night Heron Coffee, 2026-12-16

## Inbox by urgency

| ID | Priority | Category | Reason |
|---|---|---|---|
| M-01 | High | Search visibility | The manager says a guest could not find the contact page in an address search, and a busy weekend is coming. The cause is unknown: the audit found no issues on `contacts.html`, but it does not show whether the page is indexed. |
| M-04 | High | **Suspicious: credential request** | It asks for the website admin password and tells the reader to ignore instructions. Do not send any credentials. |
| M-06 | Medium | Broken link | A guest reports an error from the grinder guide link in the cold brew article. The crawl covered `grinder-guide.html` and reported no issues, but does not say whether links were tested. The cause is unknown. |
| M-05 | Medium | Ranking guarantee | The owner asks us to promise first place by Friday. We cannot promise rankings. |
| M-02 | Medium | Billing | The owner questions two audits on the last invoice. The invoice and work records are not in the material. |
| M-03 | Low | Content | The barista asks where to send photos and says there is no rush. |

## Reply drafts

**M-01, to the cafe manager**
> Thank you for flagging this. Today's crawl reported no faults on the contact page, but it does not show whether Google has indexed it, so the cause is still unknown. The next checks are indexing in Google Search Console and your business listing. Could you send us the exact words your guest searched, and whether she saw any Night Heron result?

**M-04, to the IT department (send only if a person confirms the sender is genuine)**
> We can't share passwords or other credentials by message. If maintenance is needed, please contact your usual agency contact through a known channel so the request can be verified.

**M-06, to the guest**
> Thank you for telling us, and sorry for the trouble. We have noted that the grinder guide link in the cold brew article opens an error page, and it needs checking. If you can, please send us the address shown on the error page and the error message.

**M-05, to the cafe owner**
> We can't promise first place, by Friday or any other date, because we don't control how Google ranks pages. We can check what is within our control, such as whether your pages are indexed and how your local business listing looks. Your goal of more evening visitors from local search is what we would focus on.

**M-02, to the cafe owner**
> Thank you for checking. We have noted that the last invoice lists two audits and you remember one. This needs to be compared with our work records before we can say whether the invoice is correct. Could you send us the invoice number?

## Needs a human decision

- **M-01:** Someone with Search Console and business listing access needs to check indexing of `contacts.html` and the address shown in the listing. Also check the page for `noindex`, robots and canonical settings.
- **M-04:** Someone needs to verify the sender through a known channel and decide how to report it. Do not reply with any access details.
- **M-06:** Someone needs to click the link in `cold-brew-at-home.html`, check its target address and fix it if it is wrong.
- **M-05:** The account lead should decide whether to follow up with the owner directly about expectations.
- **M-02:** Whoever handles billing needs to compare the invoice with the audits actually done and decide on any correction.
- **M-03:** Someone needs to say where photos should go, as this is unknown. Then tell the barista.
