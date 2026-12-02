---
title: 'SimpleDomControl: A Django framework for research data workflows'
tags:
  - Python
  - JavaScript
  - Django
  - research data management
  - web applications
authors:
  - name: Martin Starman
    corresponding: true
    affiliation: 1
affiliations:
  - name: Karlsruhe Institute of Technology (KIT), Germany
    index: 1
date: 2 December 2026
bibliography: paper.bib
---

# Summary

SimpleDomControl (SDC) is an open-source framework for building web applications that help research teams move, inspect, and curate data. It extends Django with reusable interface components and keeps the server responsible for deciding what users may see and change. For example, a team can build a form for editing a sample record and a list that updates when an authorized colleague changes that record. SDC also provides project guidance for AI coding assistants and lets authorized external tools work with application data. It is distributed as a Python package and a JavaScript runtime [@sdc_pypi; @sdc_npm].

# Statement of need

Research groups often need small, workflow-specific applications alongside larger systems such as electronic lab notebooks and data repositories. A lab may need an interface for transferring an experiment between notebooks or configuring how measurements move from an instrument into a repository. The researchers and developers maintaining these tools have to connect browser forms to data models, apply permissions consistently, and keep the interface in step with stored records. When the same records become accessible through a web interface and an integration API, maintaining separate model access rules for each path creates more places to update and test.

SDC provides a shared model access layer and a repeatable structure for building those interfaces. Its intended users are research software engineers and domain teams already using Django who need interactive forms, synchronized records, and controlled machine access in the same project. Its generators establish where the browser code, server code, and tests for a component live, giving both maintainers and coding agents a consistent way to find and modify them.

# State of the field

htmx adds server-rendered interactions to existing pages through HTML attributes [@htmx]. Django Unicorn provides reactive Django components that couple templates with Python classes [@unicorn]. SODAR Core is a Django-based framework for scientific data management and analysis applications. Its reusable Django apps organize resources around research projects and provide project roles, audit timelines, and background jobs [@sodar_core].

ELNdataBridge illustrates a different need within scientific data management. Researchers must be able to select matching fields from Chemotion and Herbie and save the mappings that govern synchronization [@elndatabridge_2025]. Extending SODAR Core could provide project organization and access control, while the application would still need a convention for wiring its mapping forms to the corresponding Django views and data models. SDC packages that browser-to-model layer as a standalone Django extension so applications can build their own workflow interfaces around their domain models.

The motivation for a standalone Django extension was to make component generation and model access conventions work together. An HTML interaction library can handle fragment updates, but adopting it would still require each project to choose how to pair browser and server code, synchronize model changes, and expose scoped model operations to external tools. SDC implements those choices together. That integration is most relevant when a workflow needs several of these capabilities. For a page that only renders a list or accepts a form, a conventional Django view and template require fewer framework-specific pieces.

# Software design

Each interactive component pairs a Django view with a JavaScript controller. A generator creates both halves and registers the component so the pair can be located by one name. The server renders HTML fragments over HTTP. WebSockets carry calls to controller methods and synchronize model changes to subscribed clients. Keeping rendering and permission decisions on the server reduces the amount of application state the browser has to own. In return, deployment must support persistent connections, and application developers need to work with the generated component structure.

SDC exposes model operations as tools through the Model Context Protocol (MCP) [@mcp]. The MCP endpoint, REST API, and live model interface use the model’s authorization hooks to check access. Token privileges can narrow the rights of the associated user. For example, an integration can be granted read access to a single model. Custom controller methods and direct database queries still require authorization in the application. This boundary lets teams add workflow-specific logic while keeping standard model operations subject to the same rules across transports.

SDC also derives application descriptions from model declarations, forms, and developer documentation. When these descriptions are available, an AI agent can call the MCP `describe` tool to retrieve guidance from the application’s skill data about a model and its fields. This gives the agent context for choosing a model and interpreting its records. An optional embedded assistant uses the signed-in user's browser and permissions. Project-local instructions and non-interactive generators support the separate task of developing the application. The same conventions that help a developer locate both halves of a component give coding agents a predictable way to navigate the project.

# Research impact statement

**ELNdataBridge** uses SDC for the interface of a tool that exchanges experiment data between the Chemotion and Herbie electronic lab notebooks. The published application paper identifies SDC as the Django extension used for its interface [@elndatabridge_2025]. **ShuttleBuilder**, an SDC application identified by the author, configures executables for automated instrument-data transfer. Its role is documented in a published workflow that follows cyclic voltammetry data from acquisition to publication [@fair_cv_2025]. These applications show how the framework has been used for two different integration tasks in chemistry research.

An exploratory coding-agent benchmark tested six tasks with Claude Code, with three runs per task in each condition. With the project kit, recorded cost fell from $7.65 to $3.81 and 18 of 18 runs passed the task checks, compared with 17 of 18 at baseline. A separate comparison with plain Django used different prompts and supplied capabilities, and the final kit was tuned on the same tasks. The companion benchmark archive [@sdc_benchmark] preserves the complete methods and results for both comparisons.

# AI usage disclosure

The author designed and implemented the core of SimpleDomControl before using AI tools. During later development, the author used Claude Code (Anthropic, Opus 5.5 and Sonnet 5.5) to write tests, identify and fix bugs in the author's code, and help develop the embedded AI assistant. Claude Code implemented most of the Model Context Protocol (MCP) feature under the author's supervision. The author reviewed the MCP code and ran the tests. Claude Code also served as the coding agent evaluated in the benchmark.

The author used Codex (OpenAI, GPT-6.2 Sol and GPT-6.2 Astra) to adapt the manuscript for JOSS, package the benchmark materials, and check that the archived analysis reproduced the reported tables and figure. The author read the JOSS draft and independently compared the reported benchmark results with the run records. With assistance from Codex in locating the relevant passages and records, the author checked all nine references and confirmed that each supports the claim for which it is cited.

The author personally reviewed, edited where needed, and validated all AI-assisted work included in the submission.

# Acknowledgements

Martin Starman began developing SimpleDomControl during his master’s thesis. He thanks Elena Fimmel, Markus Gumbel, and Lutz Strüngmann for their support during his master’s and doctoral studies. He thanks the co-authors with whom he used software built on SDC to develop their research ideas. In particular, he thanks his ELNdataBridge co-authors Fabian Kirchner, Martin Held, Catriona Eschke, Sayed-Ahmad Sahim, Regine Willumeit-Römer, Nicole Jung, and Stefan Bräse [@elndatabridge_2025].

The author received no specific funding for developing SDC, running the benchmark, or preparing this manuscript.

# Competing interests

The author declares no competing interests.

# References
