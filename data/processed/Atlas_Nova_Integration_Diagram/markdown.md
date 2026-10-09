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

<!-- image -->

Visual description: This is a block diagram illustrating the architecture of a system involving a web application, an API layer, a data store, and a mobile application.

The diagram is organized into two main horizontal flows, with a central API layer connecting them.

**Top Flow (Web Application and Data Store):**
*   **Atlas Web App:** A light gray rectangular box on the far left, labeled "Atlas Web App".
*   **Arrow to Atlas API Layer:** An arrow points from "Atlas Web App" to "Atlas API Layer". Above this arrow, the text "auth + role checks" indicates the function performed during this interaction.
*   **Atlas API Layer:** A green rectangular box in the center, labeled "Atlas API Layer". This acts as a central hub.
*   **Arrow to Atlas Data Store:** An arrow points from "Atlas API Layer" to "Atlas Data Store". Above this arrow, the text "system of record" describes the role of the data store.
*   **Atlas Data Store:** A light gray rectangular box on the far right, labeled "Atlas Data Store".

**Bottom Flow (Mobile Application and Read Model):**
*   **Arrow from Atlas API Layer:** A downward-pointing arrow originates from "Atlas API Layer". Below this arrow, the text "read-only mobile access" describes the nature of this connection.
*   **Nova Mobile App (iOS / Android):** A yellow rectangular box below the "Atlas API Layer", labeled "Nova Mobile App" with "(iOS / Android)" underneath.
*   **Arrow to Filtered mobile read model:** An arrow points from "Nova Mobile App (iOS / Android)" to "Filtered mobile read model". Above this arrow, the text "one-way filtered sync" describes the synchronization process.
*   **Filtered mobile read model:** A light gray rectangular box on the far right, below the "Atlas Data Store", labeled "Filtered mobile" with "read model" underneath.

**Principles Box:**
In the bottom-left corner, there is a light gray rectangular box labeled "Principles". It contains two bullet points:
*   "Shared account and roles"
*   "No standalone backend or billing"

**Overall Relationships:**
The "Atlas API Layer" serves as the interface for both the "Atlas Web App" (with authentication and role checks) and provides read-only access to the "Nova Mobile App". The "Atlas API Layer" interacts with the "Atlas Data Store" as the system of record. The "Nova Mobile App" performs a one-way filtered sync to a "Filtered mobile read model". The principles suggest a unified user management and a lean mobile backend approach.

This is a block diagram illustrating the architecture of a system involving a web application, an API layer, a data store, and a mobile application.

The diagram is organized into two main horizontal flows, with a central API layer connecting them.

**Top Flow (Web Application and Data Store):**
*   **Atlas Web App:** A light gray rectangular box on the far left, labeled "Atlas Web App".
*   **Arrow to Atlas API Layer:** An arrow points from "Atlas Web App" to "Atlas API Layer". Above this arrow, the text "auth + role checks" indicates the function performed during this interaction.
*   **Atlas API Layer:** A green rectangular box in the center, labeled "Atlas API Layer". This acts as a central hub.
*   **Arrow to Atlas Data Store:** An arrow points from "Atlas API Layer" to "Atlas Data Store". Above this arrow, the text "system of record" describes the role of the data store.
*   **Atlas Data Store:** A light gray rectangular box on the far right, labeled "Atlas Data Store".

**Bottom Flow (Mobile Application and Read Model):**
*   **Arrow from Atlas API Layer:** A downward-pointing arrow originates from "Atlas API Layer". Below this arrow, the text "read-only mobile access" describes the nature of this connection.
*   **Nova Mobile App (iOS / Android):** A yellow rectangular box below the "Atlas API Layer", labeled "Nova Mobile App" with "(iOS / Android)" underneath.
*   **Arrow to Filtered mobile read model:** An arrow points from "Nova Mobile App (iOS / Android)" to "Filtered mobile read model". Above this arrow, the text "one-way filtered sync" describes the synchronization process.
*   **Filtered mobile read model:** A light gray rectangular box on the far right, below the "Atlas Data Store", labeled "Filtered mobile" with "read model" underneath.

**Principles Box:**
In the bottom-left corner, there is a light gray rectangular box labeled "Principles". It contains two bullet points:
*   "Shared account and roles"
*   "No standalone backend or billing"

**Overall Relationships:**
The "Atlas API Layer" serves as the interface for both the "Atlas Web App" (with authentication and role checks) and provides read-only access to the "Nova Mobile App". The "Atlas API Layer" interacts with the "Atlas Data Store" as the system of record. The "Nova Mobile App" performs a one-way filtered sync to a "Filtered mobile read model". The principles suggest a unified user management and a lean mobile backend approach.

## Operational notes

| Area         | Operational position                                                                                                                                                                                           |
|--------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Availability | Nova availability follows the Atlas production service dependency. If Atlas APIs are unavailable, Nova displays the latest cached mobile view and prompts the user to retry when service connectivity returns. |
| Security     | MFA and customer-data access rules follow the Atlas policy. Mobile sessions inherit tenant boundaries from the same account and role controls used in Atlas.                                                   |
| Support      | Support tickets are logged under the customer Atlas account, even when the issue is reported from Nova.                                                                                                        |

NS-TECH-2026-002 | Version 1.0 | Effective/Issue date: 2026-04-18 | Internal use only | Page 1