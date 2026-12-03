# 0012: Frontend Framework and Hosting Provider
- Status: Proposed 
- Date: 03.12.2026
- Owner: Nahla Aljasem

## Context
For our Compliance Search application, we need a frontend that allows users to enter questions, receive answers and view the corresponding regulatory sources.
The frontend should provide a clear and user-friendly interface, be easy to maintain and support future extensions.
Our application already uses FastAPI as its backend. Therefore, the frontend must work well with the existing backend without requiring us to change its architecture.
We also need a suitable hosting provider to make the frontend accessible online. An important requirement of our project is that the chosen solution should not create additional costs.
For this decision, we compared Next.js with React + Vite as frontend development options and Vercel with Cloudflare as hosting providers.

## Decision
We decided to use Next.js as our frontend framework and selected Vercel as our preferred hosting provider, provided that its usage conditions meet our project's zero-cost requirement.

### Frontend Framework: Next.js

We decided to use Next.js because it provides a structured and flexible foundation for developing our Compliance Search frontend.
Next.js is based on React and already includes several features that are useful for building web applications.
One important advantage is its built-in routing system. This allows us to create different pages, such as a search page or a document overview, without installing an additional routing library.
Next.js also supports different rendering methods. Pages can be prepared on the server or rendered in the browser, depending on the application's requirements. This gives us more flexibility when developing and extending the frontend.
Another advantage is that Next.js provides many features within one framework. This reduces the need to select, install and configure additional tools separately.
For our Compliance Search application, this means that we can build a clear user interface for entering questions, displaying answers and presenting the corresponding sources. If additional features are needed later, the existing structure can be extended.
We also considered React with Vite. This combination offers a simpler and more lightweight approach and would be sufficient for many of our current requirements.
Since we already use FastAPI as a separate backend, we do not necessarily need the server-side functionality provided by Next.js. However, Next.js gives us additional development options without requiring us to use every available feature.
Next.js is more complex than React with Vite, but we consider its integrated functionality, project structure and flexibility beneficial for the continued development of our application.
Its close integration with Vercel is another advantage, as it can simplify the deployment process.
Overall, we chose Next.js because it supports our current frontend requirements while providing a suitable foundation for future improvements.

### Hosting Provider: Vercel

We selected Vercel as our preferred hosting provider because it offers a straightforward way to deploy and manage Next.js applications.
Vercel is closely integrated with Next.js, making it possible to deploy applications without having to configure and manage a separate web server manually.
Another important advantage is its integration with Git repositories. With a supported Git configuration, changes can be deployed automatically, which reduces the manual effort required to publish new versions.
Vercel also supports preview deployments. These allow developers to review changes before they become part of the published application. This can be useful for testing frontend improvements and receiving feedback.
For our project, Vercel would provide a convenient way to make the Compliance Search frontend accessible online while keeping frontend deployment separate from our existing FastAPI backend.
Vercel was also recommended as a possible frontend hosting solution in the Deloitte project kick-off presentation. This supports our decision to consider it, although we still need to evaluate whether it meets our specific requirements.
We compared Vercel with Cloudflare, which also provides hosting services for web applications.
Cloudflare offers free hosting options, GitHub integration and support for Next.js applications. It is therefore a suitable alternative, particularly for projects developed collaboratively.
However, deploying Next.js on Cloudflare may require additional configuration and compatibility checks. Vercel provides a more direct integration with the framework, which is the main reason for our preference.
One important limitation is that Vercel's Hobby plan is intended for personal, non-commercial use. The Hobby plan does not support direct deployment from GitHub organization repositories and has restrictions on team collaboration.
Since our project is developed by a team and must remain free of charge, we need to confirm whether Vercel can meet these requirements.
Therefore, Vercel is our preferred technical solution, but the final hosting choice depends on confirming that it can be used without additional costs.
If Vercel does not meet these requirements, Cloudflare remains a suitable alternative.



## Alternatives

| Option | Why not |
|---|---|
|Use React with Vite instead of Next.js |React with Vite is simpler and lightweight, but routing and some additional features would need to be configured separately. We preferred Next.js because it provides a more integrated structure and supports future extensions.|
|Use Cloudflare instead of Vercel|Cloudflare is a suitable alternative with free hosting options, but deploying Next.js may require additional configuration. We preferred Vercel because of its closer integration with Next.js and simpler deployment process. Cloudflare remains an alternative if Vercel cannot meet our zero-cost requirement.|


## Consequences
- Next.js provides a structured foundation for developing our Compliance Search frontend.
- Built-in routing allows us to create and manage multiple pages without an additional routing library.
- Different rendering options provide flexibility for future frontend requirements.
- The frontend can communicate with our existing FastAPI backend.
- Next.js offers integrated features that reduce the need for additional configuration.
- The framework is more complex than React with Vite, and we may not need all its functions.
- Vercel provides a convenient deployment process for Next.js applications.
- Automatic deployments and preview versions can simplify development and testing when the Git integration is supported.
- The Vercel Hobby plan has restrictions concerning commercial use and team collaboration.
- The hosting solution must be checked against our zero-cost requirement before implementation.
- Cloudflare remains an alternative if Vercel is not suitable for our project.
- The actual hosting setup and initial deployment will be handled in a separate Jira user story.