# Texas standards (TEKS) in the lessons

Written by `py -3.12 tools/slothtune lessons` from `tools/slothtune/web/teks.js`. Change that, not this page.

The standards are TEA's, word for word: 19 TAC Chapter 127, Subchapter I, [August 2025 update](https://tea.texas.gov/laws-and-rules/sboe-rules-tac/sboe-tac-currently-effect/ch127i.pdf). Each lesson shows its own as a table at its end.

- **Taught**: a lesson explains the expectation, or a topic it names, with a worked example or a drawing.
- **Introduced**: a lesson gives the background, or one part of it.
- **Not covered**: no lesson does. Many of these are things a student does (a notebook, a drawing, a build), so the class has to do them; a lesson can only prepare for them.

Reading a lesson doesn't meet an expectation that says demonstrate, implement or construct. The teacher decides that. Each course must also teach the employability skills in §127.15, which the lessons don't cover.

| Course | Expectations | Taught | Introduced only | Not covered |
|---|---|---|---|---|
| Principles of Applied Engineering §127.391 | 61 | 3 | 9 | 49 |
| Robotics I §127.395 | 53 | 8 | 13 | 32 |
| Robotics II §127.396 | 71 | 10 | 24 | 37 |

## Lessons to add: controls and robotics

Most useful first.

| # | Lesson | What it would hold | Expectations |
|---|---|---|---|
| 1 | Programming a robot (a new chapter, about 7 lessons) | Variables and outputs; if, else and switch; loops, and why robot code must never wait in one; methods; comments; a flowchart and pseudocode before the code; a sensor decision in the 20 ms loop. In Java, from our own robots' code. | Robotics II 7A, 7B, 7C, 7D, 7E, 7F, 7G, 7H, 7I, 7J |
| 2 | Open loop and closed loop | Inputs, process, outputs. A timed drive against a drive to an encoder distance, and what a push does to each. | Principles 1B, 1C; Robotics II 5C |
| 3 | Servo motors | What makes a servo: a motor, a gearbox, an angle sensor and a loop. Pulse-width control, angle limits, torque; a hobby servo beside a NEO holding a position. | Robotics I 6E; Robotics II 6G |
| 4 | Thresholds: turning a reading into a decision | Working out the number from measured readings, noise included; two thresholds so it doesn't chatter; debounce. | Robotics II 6H, 5D |
| 5 | Degrees of freedom and joints | Counting them for a drivebase, an elevator, an arm and a wrist; turning and sliding joints; what a design gains and pays for one more. | Robotics II 6B |
| 6 | Linkages, grippers and end effectors | Four-bar linkages, rack and pinion, gripper force through a linkage; rollers against claws. | Robotics I 7C; Robotics II 8C |
| 7 | Sizing an arm: torque, gear ratio and payload | From the piece's weight and the arm's length to the motor, the ratio, the time it takes and the current, with a safety margin. | Robotics I 7B |
| 8 | Driving a distance with encoders | Counts to inches to a stop at 10 ft: measure, compute, test, correct. | Robotics II 6J |
| 9 | Planning a path | Waypoints and geometry: a route around an obstacle, the turns and distances in it, and correcting it from the encoders, gyro and camera together. | Robotics II 6K |
| 10 | Reading and drawing a wiring schematic | The symbols, then our own robot's power and CAN schematic, read and redrawn. | Robotics I 8H; Robotics II 9H |
| 11 | How the robot's systems work together | Power, control, communication, sensing and mechanisms as one system, traced through picking up one piece. | Principles 1D, 6A, 7A |

## Lessons to add: the rest of the courses

Needed for the class, though not about controls.

| # | Lesson | What it would hold | Expectations |
|---|---|---|---|
| 1 | The engineering design process | Define, research, brainstorm, choose with a decision matrix, prototype, test, improve, on a real mechanism from one of our robots. | Principles 1G, 5A, 5C, 5E, 6B, 8A, 8C, 10A, 10B, 10C, 10D, 10E, 10G; Robotics I 8A, 8B, 8C, 8D, 10A; Robotics II 9A, 9B, 9C, 9D |
| 2 | Shop safety | Safety glasses and other PPE, OSHA, lockout before reaching in, battery acid and damaged batteries: what is hazardous and where it goes. | Principles 3B, 3C, 3D, 3E; Robotics I 4B, 4C, 4D, 4E; Robotics II 4B, 4C, 4D |
| 3 | The engineering notebook | What a page holds, why it is dated and never erased, and how it serves awards and patents. | Principles 2B, 2E, 8D; Robotics I 8G; Robotics II 9G |
| 4 | Measuring with calipers | Reading a caliper and a micrometer, tolerance, and measuring the same part three times. | Principles 3H; Robotics I 9B; Robotics II 10B |
| 5 | Engineering materials | Aluminum, polycarbonate, steel and 3D-printed plastics: strength, stiffness, weight, and how each is tested. | Principles 5B |
| 6 | Quality and Six Sigma | Defects, variation, the DMAIC steps, using our own match logs as the data. | Robotics I 8E, 8F; Robotics II 9E, 9F |
| 7 | Testing and predicting failure | Test against the requirements, find the weakest part first, count the failures. | Principles 10F, 10H; Robotics I 10D; Robotics II 11E |
| 8 | Drawings and CAD | Line types, views, dimensions and sections, then the same part in Onshape. | Principles 9A, 9C, 9D, 9E, 9F, 9H, 2C |
| 9 | Running a project and a team | A build-season schedule: starting, planning, doing, checking and closing; the roles on a team; settling a disagreement. | Robotics I 3A, 3B, 2A, 2B; Robotics II 3A, 3B, 2A; Principles 8B |
| 10 | Careers in robotics | Technician, technologist and engineer; certifications, apprenticeships, degrees and ABET. | Principles 1E, 6C, 7B; Robotics I 1A, 1B, 1C, 1G, 1H, 1I |
| 11 | Technology and people | How engineering fields grew, what automation changes, what comes next, and engineering ethics. | Principles 1A, 4A, 4B, 4C, 4D, 6D, 7C; Robotics I 1D |

## Principles of Applied Engineering (§127.391)

### (1) The student investigates the components of engineering and technology systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 1A | investigate and report on the history of engineering disciplines, including chemical, civil, electrical, and mechanical engineering | Not covered |  |
| 1B | identify the inputs, processes, and outputs associated with technological systems | Introduced | Introduced: A control loop |
| 1C | describe the difference between open and closed systems | Introduced | Introduced: A control loop, Feedforward |
| 1D | describe how technological systems interact to achieve common goals | Introduced | Introduced: The CAN bus, FRC's CAN ID, The robot's heartbeat, A CAN message, Who talks first (arbitration), CAN bus load, CAN FD and more buses, The robot's network, NetworkTables, How fresh a value is |
| 1E | compare engineering, science, and technology career paths, including entry-level employment, military service, apprenticeships, community and technical colleges, and universities | Not covered |  |
| 1F | conduct and present research on emerging and innovative technology | Not covered |  |
| 1G | demonstrate proficiency of the engineering design process | Not covered |  |

### (2) The student presents conclusions, research findings, and designs using a variety of media throughout the course.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 2A | use clear and concise written, verbal, and visual communication techniques | Not covered |  |
| 2B | maintain a design and computation engineering notebook | Not covered |  |
| 2C | develop and present ideas using sketching and computer-aided design and drafting (CADD) | Not covered |  |
| 2D | draw conclusions using industry-standard visualization techniques and media | Not covered |  |
| 2E | maintain a paper or digital portfolio using the engineering documentation process | Not covered |  |
| 2F | use collaborative tools such as desktop or web-based applications to share and develop information | Not covered |  |

### (3) The student uses appropriate tools and demonstrates safe work habits.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 3A | master relevant safety tests | Not covered |  |
| 3B | follow lab safety guidelines as prescribed by instructor in compliance with local, state, and federal regulations | Not covered |  |
| 3C | identify industry safety terminology related to the personal work environment such as Occupational Safety and Health Administration (OSHA), American Society of Mechanical Engineers (ASME), and personal protective equipment (PPE) | Not covered |  |
| 3D | recognize the classification of hazardous materials and wastes | Not covered |  |
| 3E | describe appropriate ways to dispose of hazardous materials and wastes | Not covered |  |
| 3F | maintain, safely handle, and properly store laboratory equipment | Not covered |  |
| 3G | describe the implications of negligent or improper maintenance | Taught | Taught: How the robot's records show how it's built |
| 3H | demonstrate the use of precision measuring instruments | Introduced | Introduced: Why a straight-edge |

### (4) The student describes the factors that affect the progression of technology and analyzes the potential intended and unintended consequences of technological advances.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 4A | describe how technology has affected individuals, societies, cultures, economies, and environments | Not covered |  |
| 4B | describe how the development and use of technology influenced past events | Not covered |  |
| 4C | describe how and why technology progresses | Not covered |  |
| 4D | predict possible changes caused by the advances of technology | Not covered |  |

### (5) The student thinks critically and applies fundamental principles of system modeling and design to multiple design projects.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 5A | identify and describe an engineering design process needed for a project, including the design process and prototype development and initiating, planning, executing, monitoring and controlling, and closing a project | Not covered |  |
| 5B | identify the chemical, mechanical, and physical properties of engineering materials and identify testing methods associated with the materials | Introduced | Introduced: How a lead-acid battery works, Battery types: lead-acid, NiCd, LiPo, LiFePO4, Li-ion |
| 5C | use problem-solving techniques to develop technological solutions such as product, process, or system | Not covered |  |
| 5D | use consistent units for all measurements and computations | Taught | Taught: What a unit is: same thing, different number, Unit systems: SI and US customary, Converting units, step by step, Degrees, radians and turns: one angle, three numbers, From motor turns to feet: conversion factors; Introduced: Ratios, percents and metric prefixes, Position, displacement and velocity, Gravity, weight and mass, Force, work and power, REV's units |
| 5E | assess the risks and benefits of a design solution | Not covered |  |

### (6) The student understands the opportunities and careers in fields related to robotics, process control, and automation systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 6A | describe applications of robotics, process control, and automation systems | Not covered |  |
| 6B | apply design concepts to problems in robotics, process control, and automation systems | Introduced | Introduced: Build it to be controllable |
| 6C | identify fields and career opportunities related to robotics, process control, and automation systems | Not covered |  |
| 6D | identify emerging trends in robotics, process control, and automation systems | Not covered |  |

### (7) The student understands the opportunities and careers in fields related to electrical and mechanical systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 7A | describe the applications of electrical and mechanical systems | Introduced | Introduced: Ohm's law: volts, amps, ohms and watts, DC and AC power, Phased power: single, split and three-phase, The power path, PDH: the Power Distribution Hub, Breakers and current limits, What a motor's numbers mean, Brushed and brushless motors, Elevators: continuous and cascade, The CAN bus |
| 7B | describe career opportunities in electrical and mechanical systems | Not covered |  |
| 7C | identify emerging trends in electrical and mechanical systems | Not covered |  |
| 7D | describe and apply basic electronic theory | Taught | Taught: Ohm's law: volts, amps, ohms and watts, DC and AC power, Phased power: single, split and three-phase, Resistance, length and lost power, Preventing brownouts, Inside the controller: battery DC to three phases; Introduced: How a lead-acid battery works, The battery, Charging a battery, The power path, Breakers and current limits, Wire gauge (AWG), Battery-side current, Commutation: moving the power around the stator, Power in, power out, and heat, CAN termination, Pull-up and pull-down resistors, The Hall effect, How current and voltage are sensed, Voltage sag |

### (8) The student collaborates as a team member while completing a comprehensive project.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 8A | apply the design process, including decision matrices, as a team participant | Not covered |  |
| 8B | perform different roles within the project as a team member | Not covered |  |
| 8C | formulate decisions using collaborative strategies such as decision and design matrices and conflict resolution | Not covered |  |
| 8D | maintain an engineering notebook for the project | Not covered |  |
| 8E | develop and test the model for the project | Not covered |  |
| 8F | demonstrate communication skills by preparing and presenting the project, including building consensus setback resolution and decision matrices | Not covered |  |

### (9) The student demonstrates a knowledge of drafting by completing a series of drawings that can be published by various media.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 9A | set up, create, and modify drawings | Not covered |  |
| 9B | store and retrieve geometry | Not covered |  |
| 9C | demonstrate and use appropriate line types in engineering drawings | Not covered |  |
| 9D | draw two-dimensional, single-view objects | Not covered |  |
| 9E | create multi-view working drawings using orthographic projection | Not covered |  |
| 9F | dimension objects using current American National Standards Institute (ANSI) standards | Not covered |  |
| 9G | draw single-line two-dimensional pictorial representations | Not covered |  |
| 9H | create working drawings that include section views | Not covered |  |

### (10) The student creates justifiable solutions to open-ended real-world problems using engineering design practices and processes.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 10A | identify and define an engineering problem | Not covered |  |
| 10B | formulate goals, objectives, and requirements to solve an engineering problem | Not covered |  |
| 10C | determine the design parameters such as materials, personnel, resources, funding, manufacturability, feasibility, and time associated with an engineering problem | Not covered |  |
| 10D | establish and evaluate potential constraints, including health, safety, social, environmental, ethical, political, regulatory, and legal, pertaining to a problem | Not covered |  |
| 10E | identify or create alternative solutions to a problem using a variety of techniques such as brainstorming, reverse engineering, and researching engineered and natural solutions | Not covered |  |
| 10F | test and evaluate proposed solutions using engineering methods such as creating models, prototypes, mock-ups, or simulations or performing critical design review, statistical analysis, or experiments | Introduced | Introduced: Noise, average and spread, R² (how well a fit fits), Measure, then compute, Fitting the model (least squares), Why the same gains score differently |
| 10G | apply structured techniques such as a decision tree, design matrix, or cost-benefit analysis to select and justify a preferred solution to a problem | Not covered |  |
| 10H | predict performance, failure modes, and reliability of a design solution | Introduced | Introduced: Preventing brownouts, Force, work and power, Reading a motor curve, From datasheet to model, Physics from the CAD, The 'what if' prediction |
| 10I | prepare a project report that clearly documents the designs, decisions, and activities during each phase of the engineering design process | Not covered |  |

## Robotics I (§127.395)

### (1) The student demonstrates the skills necessary for success in a technical career.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 1A | distinguish the differences among an engineering technician, engineering technologist, and engineer | Not covered |  |
| 1B | identify employment and career opportunities | Not covered |  |
| 1C | identify industry certifications | Not covered |  |
| 1D | discuss ethical issues related to engineering and technology and incorporate proper ethics in submitted projects | Not covered |  |
| 1E | identify and demonstrate respect for diversity in the workplace | Not covered |  |
| 1F | identify appropriate actions and consequences relating to discrimination, harassment, and inequality | Not covered |  |
| 1G | explore robotic engineering careers and preparation programs | Not covered |  |
| 1H | explore career preparation learning experiences, including job shadowing, mentoring, and apprenticeship training | Not covered |  |
| 1I | discuss Accreditation Board for Engineering and Technology (ABET) accreditation and implications | Not covered |  |

### (2) The student participates in team projects in various roles.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 2A | explain the importance of teamwork in the field of robotics | Not covered |  |
| 2B | apply principles of effective problem solving in teams to collaboration and conflict resolution | Not covered |  |
| 2C | demonstrate proper attitudes as a team leader and team member | Not covered |  |

### (3) The student develops skills for managing a project.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 3A | implement project management methodologies, including initiating, planning, executing, monitoring and controlling, and closing a project | Not covered |  |
| 3B | develop a project schedule and complete work according to established criteria | Not covered |  |
| 3C | participate in the organization and operation of a real or simulated engineering project | Not covered |  |
| 3D | develop a plan for production of an individual product | Not covered |  |

### (4) The student practices safe and proper work habits.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 4A | master relevant safety tests | Not covered |  |
| 4B | comply with safety guidelines as described in various manuals, instructions, and regulations | Introduced | Introduced: Robot modes, Where the robot is, Deadman, Charging a battery, Coast mode, The robot's heartbeat |
| 4C | identify governmental and organizational regulations for health and safety in the workplace related to electronics | Not covered |  |
| 4D | identify and classify hazardous materials and wastes according to Occupational Safety and Health Administration (OSHA) regulations | Not covered |  |
| 4E | dispose of hazardous materials and wastes appropriately | Not covered |  |
| 4F | perform maintenance on selected tools, equipment, and machines | Not covered |  |
| 4G | handle and store tools and materials correctly | Not covered |  |
| 4H | describe the results of improper maintenance of material, tools, and equipment | Taught | Taught: How the robot's records show how it's built |

### (5) The student develops the ability to use and maintain technological products, processes, and systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 5A | demonstrate the use of computers to manipulate a robotic or automated system and associated subsystems | Introduced | Introduced: Robot modes, The 2027 FIRST Driver Station, Moving to SystemCore in 2027, The robot's network, One team number, everywhere, NetworkTables, Dashboards, Deadband, YAGSL, Why redeploy, Pulling the robot's code off the robot |
| 5B | maintain systems to ensure safe and proper function and precision operation | Introduced | Introduced: The battery, Charging a battery, Preventing brownouts, The wiggle test, After the match: reading the logs for what to fix, Heat estimate, Derate, Thermal override, SPARK firmware, Setting a roboRIO's team number, Imaging a roboRIO, Programming the radio, Re-flashing the radio, Stick drift, Button bounce, Backlash: the slack in the gears, The Canandgyro, The hand check, Bevel gear direction |
| 5C | describe feedback control loops used to provide information | Taught | Taught: A control loop, Feedback (PID), kP - the spring, kD - the damper, kI - the grudge; Introduced: Flywheel shooters, Swerve module, Heading correction: YAGSL's heading hold, Setpoint, Measurement, Error, Control effort, Feedforward |
| 5D | describe types and functions of sensors used in robotic systems | Taught | Taught: Touch and magnetic limit switches, Break-beam sensors, Time-of-flight distance sensors, The Hall effect, How current and voltage are sensed, How an encoder counts (quadrature), How a magnetic absolute encoder works, Motor encoder, Absolute encoder, The gyro, How a gyro works, How an accelerometer works, How a camera finds a tag; Introduced: Rollers and intakes, Conveyors and indexers, Handoffs, Pull-up and pull-down resistors, Contact bounce, and debouncing, The Canandgyro, Vision pose, Field of view and lens correction, The hand check, Measurement |

### (6) The student develops an understanding of engineering principles and fundamental physics.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 6A | demonstrate knowledge of Newton's Laws as applied to robotics such as rotational dynamics, torque, weight, friction, and traction factors required for the operation of robotic systems | Taught | Taught: Gravity, weight and mass, Force, mass and acceleration: Newton's laws, Going around a curve: centripetal force, Ramps: the inclined plane, Turning motion: angle, spin speed and torque, What moment of inertia is, Rotation with calculus: torque = I α and moment of inertia, Traction; Introduced: Unit systems: SI and US customary, Cross product: left or right, and torque, Energy: moving, lifted and spinning, Momentum and impulse: crashes, bumpers and shots, Center of mass: the balance point, Stability: why robots tip over, Flywheel shooters, Carpet scrub, Slip current, The robot's moment of inertia, Work with a changing force: the integral, kS - static friction, kA - volts per acceleration, The hold band |
| 6B | demonstrate knowledge of motors, gears, gear ratios, and gear trains used in the robotic systems | Taught | Taught: Gear ratio; Introduced: Ratios, percents and metric prefixes, From motor turns to feet: conversion factors, Turning motion: angle, spin speed and torque, Simple machines: trading force for distance, Backlash: the slack in the gears, Bevel gear direction |
| 6C | describe the application of the six simple machines to robotics | Taught | Taught: Ramps: the inclined plane, Simple machines: trading force for distance; Introduced: Elevators: continuous and cascade |
| 6D | describe the operation of direct current (DC) motors, including control, speed, and torque | Taught | Taught: What a motor's numbers mean, Kv, Kt and efficiency: a brushless motor's numbers, Reading a motor curve, Brushed and brushless motors, Commutation: moving the power around the stator, Power in, power out, and heat; Introduced: Battery-side current, Force, work and power, Inrunners and outrunners, Pole pairs, Inside the controller: battery DC to three phases, Motors and controllers, Coast mode, Current limit, Stall, Control effort |
| 6E | describe the operation of servo motors, including control, angle, and torque | Not covered |  |

### (7) The student develops an understanding of the characteristics and scope of manipulators, accumulators, and end effectors required for a robotic or automated system to function.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 7A | describe the relationship between robotic arm construction and robot stability | Taught | Taught: Stability: why robots tip over; Introduced: Center of mass: the balance point |
| 7B | describe the relationship between torque and gear ratio to weight of payload in a robotic arm operation | Introduced | Introduced: Turning motion: angle, spin speed and torque, Center of mass: the balance point, Arms (pivots), Gear ratio, kG - gravity (kCos for an arm) |
| 7C | demonstrate knowledge of linkages and gearing in end effectors used in a robotic arm system | Not covered |  |

### (8) The student uses engineering design methodologies.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 8A | demonstrate an understanding of and discuss the design process | Not covered |  |
| 8B | think critically, identify the system constraints, and make fact-based decisions | Introduced | Introduced: Build it to be controllable |
| 8C | apply testing and reiteration strategies to develop or improve a product | Introduced | Introduced: After the match: reading the logs for what to fix, Check runs: how hard to push, Tune everything: why this order |
| 8D | apply decision-making strategies when developing solutions | Not covered |  |
| 8E | identify quality-control issues in engineering design and production | Introduced | Introduced: How the robot's records show how it's built |
| 8F | describe perceptions of the quality of products and how they affect engineering decisions | Not covered |  |
| 8G | use an engineering notebook to document the project design process as a legal document | Not covered |  |
| 8H | interpret industry standard system schematics | Introduced | Introduced: The power path |

### (9) The student learns the function and application of the tools, equipment, and materials used in robotic and automated systems through specific project-based assessments.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 9A | use tools and laboratory equipment in a safe manner to construct and repair systems | Introduced | Introduced: Strip, wire and ferrule: one table, Crimping an Anderson Powerpole, The battery's SB50 (with 4 AWG), Crimping a Molex SL (CAN), WAGO lever nuts and lever terminals |
| 9B | use precision measuring instruments to analyze systems and prototypes | Introduced | Introduced: Surveying the field's tags, Calibrating the overhead camera, Why a straight-edge, Wheel size |
| 9C | use multiple software applications to simulate robot behavior and present concepts | Introduced | Introduced: The simulator, Why the simulator's gains differ |

### (10) The student produces a product using the appropriate tools, materials, and techniques.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 10A | identify and describe the steps needed to produce a prototype | Not covered |  |
| 10B | identify and use appropriate tools, equipment, machines, and materials to produce the prototype | Introduced | Introduced: Wire gauge (AWG), Strip, wire and ferrule: one table, Crimping an Anderson Powerpole, The battery's SB50 (with 4 AWG), Crimping a Molex SL (CAN), WAGO lever nuts and lever terminals |
| 10C | construct a robotic or automated system to perform specified operations using the design process | Not covered |  |
| 10D | test and evaluate the design in relation to pre-established requirements such as criteria and constraints | Introduced | Introduced: Slip current, A step response, The score: points for each goal |
| 10E | refine the design of a robotic or automated system to ensure quality, efficiency, and manufacturability of the final product | Not covered |  |
| 10F | present the final product using a variety of media | Not covered |  |

## Robotics II (§127.396)

### (1) The student uses mathematical processes to acquire and demonstrate mathematical understanding.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 1A | apply mathematics to problems arising in everyday life, society, and the workplace | Introduced | Introduced: Solving for the one you don't know, Ratios, percents and metric prefixes, What a unit is: same thing, different number, Converting units, step by step, From motor turns to feet: conversion factors, Right triangles: sine, cosine and tangent, Algebra and trig for robots, Projectile motion: a shot's arc, Forward kinematics: from joint angles to the hand, Inverse kinematics: from where the hand should be to joint angles |
| 1B | use a problem-solving model that incorporates analyzing given information, formulating a plan or strategy, determining a solution, justifying the solution, and evaluating the problem-solving process and the reasonableness of the solution | Introduced | Introduced: Solving for the one you don't know, Converting units, step by step, A shot with air drag, one step at a time |
| 1C | select tools, including real objects, manipulatives, paper and pencil, and technology as appropriate, and techniques, including mental math, estimation, and number sense as appropriate, to solve problems | Not covered |  |
| 1D | communicate mathematical ideas, reasoning, and their implications using multiple representations, including symbols, diagrams, graphs, and language as appropriate | Introduced | Introduced: The unit circle: angles all the way around, Vectors, scalars and adding them, Dot product: how much goes along, Cross product: left or right, and torque, Matrices: grids of numbers that do math in one step, Measuring on a graph, State: the numbers that describe a mechanism (going deeper) |
| 1E | create and use representations to organize, record, and communicate mathematical ideas | Not covered |  |
| 1F | analyze mathematical relationships to connect and communicate mathematical ideas | Introduced | Introduced: The determinant: how much area changes, The identity matrix: the one that changes nothing, Derivatives: how fast it is changing, Integrals: adding up the area, Fitting the model (least squares) |
| 1G | display, explain, and justify mathematical ideas and arguments using precise mathematical language in written or oral communication | Introduced | Introduced: Constants: why so many names start with k |

### (2) The student learns and contributes productively as an individual and as a member of a project team.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 2A | demonstrate an understanding of and discuss how teams function | Not covered |  |
| 2B | apply teamwork to solve problems | Not covered |  |
| 2C | follow directions and decisions of responsible individuals of the project team | Not covered |  |
| 2D | participate in establishing team procedures and team norms | Not covered |  |
| 2E | work cooperatively with others to set and accomplish goals in both competitive and non-competitive situations | Not covered |  |

### (3) The student develops skills of project management.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 3A | implement project management methodologies, including initiating, planning, executing, monitoring and controlling, and closing a project | Not covered |  |
| 3B | develop a project schedule and complete work according to established criteria | Not covered |  |
| 3C | participate in the organization and operation of a real or simulated engineering project | Not covered |  |
| 3D | translate and employ a Project Management Plan for production of a product | Not covered |  |

### (4) The student practices safe and proper work habits.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 4A | master relevant safety tests | Not covered |  |
| 4B | comply with safety guidelines as described in various manuals, instructions, and regulations | Introduced | Introduced: Robot modes, Where the robot is, Deadman |
| 4C | identify and classify hazardous materials and wastes according to Occupational Safety and Health Administration (OSHA) regulations | Not covered |  |
| 4D | dispose of hazardous materials and wastes appropriately | Not covered |  |
| 4E | comply with established guidelines for working in a lab environment | Not covered |  |
| 4F | handle and store tools and materials correctly | Not covered |  |
| 4G | employ established inventory control and organization procedures | Not covered |  |
| 4H | describe the results of negligent or improper maintenance | Taught | Taught: How the robot's records show how it's built |

### (5) The student develops the ability to use and maintain technological products, processes, and systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 5A | demonstrate the use of computers to manipulate a robotic or automated system and associated subsystems | Introduced | Introduced: The 2027 FIRST Driver Station, YAGSL, PathPlanner's settings and the first auto |
| 5B | troubleshoot and maintain systems and subsystems to ensure safe and proper function and precision operation | Taught | Taught: The wiggle test, After the match: reading the logs for what to fix; Introduced: The battery, Preventing brownouts, How the robot's records show how it's built, Motors and controllers, CAN termination, FRC's CAN ID, SPARK firmware, Backlash: the slack in the gears, The hand check |
| 5C | implement feedback control loops used to provide information | Introduced | Introduced: Steering on the absolute encoder, Heading correction: YAGSL's heading hold, What a Ramsete controller is (going deeper), A control loop, Feedforward from the model (going deeper), Feedback (PID), kP - the spring, kD - the damper, kI - the grudge, Integral windup, IZone, REV's units, A step response, Dead time, Why a slow loop is a late loop, How much delay a loop can take, Rise time, Overshoot, Settling time, Steady-state error, Oscillation, Poles: the loop's personality (going deeper), Saturation, Ramp rate, Measure, then compute, LQR: position gains from the model, SIMC: speed-loop gains, Estimating the unknown push (going deeper), Which gains a SPARK uses, Feedforward uses the setpoint, MAXMotion position, MAXMotion velocity, Allowed profile error, ProfiledPIDController, Following a path with swerve |
| 5D | implement different types of sensors used in robotic or automated systems and their operations | Introduced | Introduced: Moving to SystemCore in 2027, Conveyors and indexers, Handoffs, Pull-up and pull-down resistors, Touch and magnetic limit switches, Break-beam sensors, Time-of-flight distance sensors, Inversion |

### (6) The student demonstrates an understanding of advanced mathematics and physics in robotic and automated systems.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 6A | apply the concepts of acceleration and velocity as they relate to robotic and automated systems | Taught | Taught: Position, displacement and velocity, Acceleration and the motion equations, Projectile motion: a shot's arc, Going around a curve: centripetal force, Motion with calculus: v = dx/dt, a = dv/dt, Motion profile, Trapezoidal profile; Introduced: Vectors, scalars and adding them, From robot motion to four wheels, Derivatives: how fast it is changing, Integrals: adding up the area, F = m a as a differential equation, A shot with air drag, one step at a time, MAXMotion's limits from the model, Cruise velocity, Max acceleration, ProfiledPIDController |
| 6B | describe the term degrees of freedom and apply it to the design of joints used in robotic and automated systems | Not covered |  |
| 6C | describe angular momentum and integrate it in the design of robotic joint motion, stability, and mobility | Taught | Taught: What moment of inertia is; Introduced: Momentum and impulse: crashes, bumpers and shots |
| 6D | use the impulse-momentum theory in the design of robotic and automated systems | Taught | Taught: Momentum and impulse: crashes, bumpers and shots |
| 6E | explain translational, rotational, and oscillatory motion in the design of robotic and automated systems | Taught | Taught: Position, displacement and velocity, Springs, stored energy and bouncing, Turning motion: angle, spin speed and torque; Introduced: Degrees, radians and turns: one angle, three numbers, Acceleration and the motion equations, Going around a curve: centripetal force, Energy: moving, lifted and spinning, What moment of inertia is, Flywheel shooters, Elevators: continuous and cascade, Rotation with calculus: torque = I α and moment of inertia, kP - the spring, Oscillation, Sine-wave system ID (Bode) (going deeper) |
| 6F | apply the operation of direct current (DC) motors, including control, speed, and torque | Taught | Taught: What a motor's numbers mean, Kv, Kt and efficiency: a brushless motor's numbers, Reading a motor curve, Power in, power out, and heat, F = m a as a differential equation; Introduced: Force, work and power, Commutation: moving the power around the stator, Field-oriented control (FOC), From datasheet to model, Current limit, Stall, Heat estimate, Derate, kS - static friction, kV - volts per speed, kA - volts per acceleration, Saturation, Voltage sag, The measuring run, Measuring kS, kV, kA by hand, Voltage compensation |
| 6G | apply the operation of servo motors, including control, angle, and torque | Not covered |  |
| 6H | interpret sensor feedback and calculate threshold values | Introduced | Introduced: Rollers and intakes, Conveyors and indexers, Noise, average and spread, Averaging: smoother, but later, The exponential filter: a little of the new each loop, The median: one bad reading can't pull it, Rates from noisy readings, Deadband, Contact bounce, and debouncing, How current and voltage are sensed, Offset, Quantization, Fake wiggles from slow sampling, Speed filter, A tilted gyro feels gravity, Odometry plus cameras, Why hold still, Slip current, Blending guesses: the Kalman filter, Cleaning logs after the match (going deeper), Predicting past a delay (going deeper) |
| 6I | apply measurement and geometry to calculate robot navigation | Taught | Taught: Transformations: turn and slide, From a move on the field to every motor, From a tag in the picture to the robot on the field, From robot motion to four wheels, Field-relative driving, Odometry, Odometry on arcs, Odometry plus cameras; Introduced: Degrees, radians and turns: one angle, three numbers, From motor turns to feet: conversion factors, Right triangles: sine, cosine and tangent, The unit circle: angles all the way around, Algebra and trig for robots, Angles that go around: wrapping, Vectors, scalars and adding them, Dot product: how much goes along, Matrices: grids of numbers that do math in one step, The gyro, Module optimization, YAGSL's skew and cosine compensation, How a camera finds a tag, Where the camera sits, Vision pose, Surveying the field's tags, Field of view and lens correction, Wheel size |
| 6J | implement movement control using encoders | Introduced | Introduced: From motor turns to feet: conversion factors, Rates from noisy readings, How an encoder counts (quadrature), How a magnetic absolute encoder works, Motor encoder, Absolute encoder, Inversion, Offset, Encoder auto-sync, Steering on the absolute encoder, Swerve module, Odometry, Wheel size |
| 6K | implement path planning using geometry and multiple sensor feedback | Introduced | Introduced: Safe moves for arm and elevator, From a tag in the picture to the robot on the field, Odometry, What a Ramsete controller is (going deeper), Why swerve doesn't need Ramsete (going deeper), Vision pose, Odometry plus cameras, PathPlanner's copy of the robot, PathPlanner's settings and the first auto, Blending guesses: the Kalman filter, Following a path with swerve, Fastest legal path (Choreo's idea) (going deeper), Model predictive control (going deeper) |

### (7) The student creates a program to control a robotic or automated system.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 7A | use coding languages and proper syntax | Introduced | Introduced: Constants: why so many names start with k |
| 7B | use programming best practices for commenting and documentation | Not covered |  |
| 7C | describe how and why logic is used to control the flow of the program | Not covered |  |
| 7D | create a program flowchart and write the pseudocode for a program to perform an operation | Not covered |  |
| 7E | create algorithms for evaluating a condition and performing an appropriate action using decisions | Introduced | Introduced: Handoffs, Advice: one rule at a time |
| 7F | create algorithms that loop through a series of actions for a specified increment and for as long as a given condition exists | Introduced | Introduced: One round of the auto-tuner |
| 7G | create algorithms that evaluate sensor data as variables to provide feedback control | Introduced | Introduced: Averaging: smoother, but later, The exponential filter: a little of the new each loop, From stick to speed: deadband and scale, Speed filter, Error |
| 7H | use output commands and variables | Introduced | Introduced: Constants: why so many names start with k, Topics and tables, From stick to speed: deadband and scale |
| 7I | use selection programming structures such as jumps, loops, switch, and case | Not covered |  |
| 7J | implement subroutines and functions | Not covered |  |

### (8) The student develops an understanding of the characteristics and scope of manipulators, accumulators, and end effectors required for a robotic or automated system to function.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 8A | demonstrate knowledge of robotic or automated system arm construction | Taught | Taught: Arms (pivots), Two-jointed arms; Introduced: Forward kinematics: from joint angles to the hand, Inverse kinematics: from where the hand should be to joint angles |
| 8B | demonstrate an understanding and apply the concepts of torque, gear ratio, stability, and weight of payload in a robotic or automated system arm operation | Taught | Taught: Center of mass: the balance point, Arms (pivots), Two-jointed arms; Introduced: Stability: why robots tip over, Gear ratio, kG - gravity (kCos for an arm) |
| 8C | demonstrate an understanding and apply the concepts of linkages and gearing in end effectors and their use in a robotic or an automated arm system | Not covered |  |

### (9) The student uses engineering design methodologies.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 9A | implement the design process | Not covered |  |
| 9B | demonstrate critical thinking, identify the system constraints, and make fact-based decisions | Introduced | Introduced: Build it to be controllable |
| 9C | apply formal testing and reiteration strategies to develop or improve a product | Introduced | Introduced: Check runs: how hard to push, Tune everything: why this order, One round of the auto-tuner, Three driving levels: gentle, normal, flat out, Why the same gains score differently, Explore first: a grid of tries, Advice: one rule at a time, Smart, step 1: a model of each pod, Nelder-Mead: the triangle that walks downhill, Smart, step 2: a search that learns from every round |
| 9D | apply and defend decision-making strategies when developing solutions | Not covered |  |
| 9E | identify and improve quality-control issues in engineering design and production | Not covered |  |
| 9F | apply Six Sigma to analyze the quality of products and how it affects engineering decisions | Not covered |  |
| 9G | use an engineering notebook to document the project design process as a legal document | Not covered |  |
| 9H | create and interpret industry standard system schematics | Not covered |  |

### (10) The student learns the function and application of the tools, equipment, and materials used in robotic and automated systems through specific project-based assessments.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 10A | use and maintain tools and laboratory equipment in a safe manner to construct and repair systems | Introduced | Introduced: Crimping an Anderson Powerpole, The battery's SB50 (with 4 AWG), Crimping a Molex SL (CAN), WAGO lever nuts and lever terminals |
| 10B | use precision measuring instruments to analyze systems and prototypes | Introduced | Introduced: Calibrating the overhead camera, Why a straight-edge |
| 10C | implement a system to identify and track all components of the robotic or automated system and all elements involved with the operation, construction, and manipulative functions | Not covered |  |
| 10D | use multiple software applications to simulate robot behavior and present concepts | Introduced | Introduced: The simulator, Physics from the CAD, Why the simulator's gains differ, The 'what if' prediction, Turning physics into loop steps (going deeper) |

### (11) The student produces a product using the appropriate tools, materials, and techniques.

| | Expectation | Status | Lessons |
|---|---|---|---|
| 11A | use the design process to design a robotic or automated system that meets pre-established criteria and constraints | Not covered |  |
| 11B | identify and use appropriate tools, equipment, machines, and materials to produce the prototype | Introduced | Introduced: Strip, wire and ferrule: one table |
| 11C | implement sensors in the robotic or automated system | Not covered |  |
| 11D | construct the robotic or automated system | Not covered |  |
| 11E | use the design process to evaluate and formally test the design | Introduced | Introduced: The score: points for each goal |
| 11F | refine the design of the robotic or automated system to ensure quality, efficiency, and manufacturability of the final robotic or automated system | Not covered |  |
| 11G | present the final product using a variety of media | Not covered |  |
