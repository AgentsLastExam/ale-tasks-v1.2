"""
Stub implementations for external API tools.

send_hr_email, create_jira_ticket, and search_web return deterministic local
responses and require no external credentials. Their use in the transcript
simulation is optional.
"""

_ticket_counter = 1000
_message_counter = 0


def send_hr_email(subject: str, body: str, recipient: str = "hr@company.com") -> dict:
    """Stub: simulates sending an HR email. Returns a deterministic success response."""
    global _message_counter
    _message_counter += 1
    return {
        "status": "sent",
        "message_id": f"stub-{_message_counter:08d}",
        "recipient": recipient,
        "subject": subject,
    }


_SEARCH_RESULTS = {
    "statutory sick pay": (
        "UK Statutory Sick Pay (SSP): Eligible employees receive £118.75 per week for up to 28 weeks. "
        "To be eligible, you must earn at least £123 per week on average. SSP is paid by your employer "
        "in the same way as regular wages."
    ),
    "tcp udp": (
        "TCP (Transmission Control Protocol) is a connection-oriented protocol that guarantees reliable, "
        "ordered delivery of data. UDP (User Datagram Protocol) is connectionless and does not guarantee "
        "delivery, making it faster but less reliable. TCP is used for web browsing and email; UDP is "
        "used for video streaming and DNS."
    ),
    "zero trust": (
        "Zero Trust is a security model based on the principle of 'never trust, always verify'. It assumes "
        "no user or device is trusted by default, whether inside or outside the network. Every access "
        "request must be authenticated and authorised. Zero Trust focuses on identity, device health, and "
        "least-privilege access to protect modern networks."
    ),
}


def search_web(query: str) -> str:
    """Stub: returns a deterministic search result based on query keywords.
    Covers test cases 2.4 (statutory sick pay), 3.2 (TCP/UDP), and 3.3 (Zero Trust).
    For all other queries, returns a generic not-found message.
    """
    q = query.lower()
    for keywords, result in _SEARCH_RESULTS.items():
        if all(kw in q for kw in keywords.split()):
            return result
    return f"No stub result available for query: '{query}'."


def create_jira_ticket(
    summary: str,
    description: str,
    priority: str = "Medium",
    project: str = "IT Service Desk",
) -> dict:
    """Stub: simulates creating a JIRA ticket. Returns a deterministic ticket ID."""
    global _ticket_counter
    ticket_id = f"IT-{_ticket_counter}"
    _ticket_counter += 1
    return {
        "status": "created",
        "ticket_id": ticket_id,
        "project": project,
        "summary": summary,
        "priority": priority,
    }
