Northstar Industries Ltd

Atlas-Nova Integration Diagram

## Atlas-Nova Integration Diagram

Technical note for internal architecture and support teams

## Purpose

This note summarises the production integration pattern between Atlas v4.2 and Nova v2.1. Nova is a mobile companion application for Atlas customers and is not sold or operated as a standalone product.

## Integration principles

- Nova users authenticate against the same organisation account and role model used in Atlas.
- Nova receives a one-way, read-only sync of selected Atlas entities: inventory status, delivery progress, shipment exceptions and driver check-in events.
- Nova does not maintain a separate customer database, billing workflow or operational backend.
- Write actions remain in Atlas. Nova can display exception alerts and driver check-in status, but it cannot change inventory, routes or warehouse records.

## Architecture view

Atlas Web App
Atlas API Layer
Atlas Data Store
Nova Mobile App
(iOS / Android)
Filtered mobile
read model
auth + role
checks
system of
record
read-only mobile access
one-way
filtered sync
Principles
• Shared account and roles
• No standalone backend or billing
<!-- image -->

Visual description: This image is a flowchart illustrating a system architecture with several components and their interactions.

**Components and Relationships:**

The diagram is organized into two main horizontal flows, with a "Principles" box at the bottom left.

**Top Flow:**
*   **Atlas Web App:** A light gray rectangular box on the far left, labeled "Atlas Web App".
*   **Atlas API Layer:** A teal rectangular box to the right of "Atlas Web App", labeled "Atlas API Layer". An arrow points from "Atlas Web App" to "Atlas API Layer", with the text "auth + role checks" above the arrow, indicating that the web app interacts with the API layer after authentication and role checks.
*   **Atlas Data Store:** A light gray rectangular box on the far right, labeled "Atlas Data Store". An arrow points from "Atlas API Layer" to "Atlas Data Store", with the text "system of record" above the arrow, indicating that the API layer interacts with the data store as the system of record.

**Bottom Flow:**
*   **Nova Mobile App (iOS / Android):** A gold rectangular box below "Atlas API Layer", labeled "Nova Mobile App" with "(iOS / Android)" underneath. An arrow points downwards from "Atlas API Layer" to "Nova Mobile App", with the text "read-only mobile access" next to the arrow, indicating that the mobile app has read-only access to the API layer.
*   **Filtered mobile read model:** A light gray rectangular box to the right of "Nova Mobile App", labeled "Filtered mobile" with "read model" underneath. An arrow points from "Nova Mobile App" to "Filtered mobile read model", with the text "one-way filtered sync" above the arrow, indicating a one-way filtered synchronization from the mobile app to the read model.

**Principles Box:**
*   At the bottom left, there is a light gray rectangular box labeled "Principles".
*   Inside this box, two bullet points are listed:
    *   "Shared account and roles"
    *   "No standalone backend or billing"

**Overall Structure:**
The diagram shows how a web application and a mobile application interact with a central API layer, which in turn communicates with a data store. The mobile app also has its own filtered read model. The principles highlight shared accounts/roles and the absence of a standalone backend or billing for the mobile component.

This image is a flowchart illustrating a system architecture with several components and their interactions.

**Components and Relationships:**

The diagram is organized into two main horizontal flows, with a "Principles" box at the bottom left.

**Top Flow:**
*   **Atlas Web App:** A light gray rectangular box on the far left, labeled "Atlas Web App".
*   **Atlas API Layer:** A teal rectangular box to the right of "Atlas Web App", labeled "Atlas API Layer". An arrow points from "Atlas Web App" to "Atlas API Layer", with the text "auth + role checks" above the arrow, indicating that the web app interacts with the API layer after authentication and role checks.
*   **Atlas Data Store:** A light gray rectangular box on the far right, labeled "Atlas Data Store". An arrow points from "Atlas API Layer" to "Atlas Data Store", with the text "system of record" above the arrow, indicating that the API layer interacts with the data store as the system of record.

**Bottom Flow:**
*   **Nova Mobile App (iOS / Android):** A gold rectangular box below "Atlas API Layer", labeled "Nova Mobile App" with "(iOS / Android)" underneath. An arrow points downwards from "Atlas API Layer" to "Nova Mobile App", with the text "read-only mobile access" next to the arrow, indicating that the mobile app has read-only access to the API layer.
*   **Filtered mobile read model:** A light gray rectangular box to the right of "Nova Mobile App", labeled "Filtered mobile" with "read model" underneath. An arrow points from "Nova Mobile App" to "Filtered mobile read model", with the text "one-way filtered sync" above the arrow, indicating a one-way filtered synchronization from the mobile app to the read model.

**Principles Box:**
*   At the bottom left, there is a light gray rectangular box labeled "Principles".
*   Inside this box, two bullet points are listed:
    *   "Shared account and roles"
    *   "No standalone backend or billing"

**Overall Structure:**
The diagram shows how a web application and a mobile application interact with a central API layer, which in turn communicates with a data store. The mobile app also has its own filtered read model. The principles highlight shared accounts/roles and the absence of a standalone backend or billing for the mobile component.

## Operational notes

| Area         | Operational position                                                                                                                                                                                           |
|--------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Availability | Nova availability follows the Atlas production service dependency. If Atlas APIs are unavailable, Nova displays the latest cached mobile view and prompts the user to retry when service connectivity returns. |
| Security     | MFA and customer-data access rules follow the Atlas policy. Mobile sessions inherit tenant boundaries from the same account and role controls used in Atlas.                                                   |
| Support      | Support tickets are logged under the customer Atlas account, even when the issue is reported from Nova.                                                                                                        |

NS-TECH-2026-002 | Version 1.0 | Effective/Issue date: 2026-04-18 | Internal use only | Page 1