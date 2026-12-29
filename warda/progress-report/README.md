# Resource-Efficient Floorplan-Based Visual Localization for Embedded Robotic Platforms

**Warda Ul Hasan** · MSc Computer Engineering, American University of Sharjah · g00090299@alumni.aus.edu  
**Supervisor:** Dr. Mohamed Hassan, American University of Sharjah  
*Thesis progress draft, 29 December 2026*

> This page is the progress report converted to Markdown. The formatted version is [`Thesis_Progress_Report_IEEE.pdf`](Thesis_Progress_Report_IEEE.pdf) (IEEE format), and its LaTeX source is [`Thesis_Progress_Report_IEEE.tex`](Thesis_Progress_Report_IEEE.tex). Section, table and figure numbers are the same in both.

## Abstract

A robot can estimate its position indoors from a camera and the building’s floorplan. Recent methods use large neural networks and report their speed on desktop hardware. Small robots, such as drones and home robots, however, carry boards with limited memory and computing power. We therefore investigate to what extent such a system can be compressed and accelerated, and which factors limit it on each of four small boards. We first reproduce two published methods, F3Loc and UnLoc. We then show that one setting in F3Loc’s released test scripts lowers its single-photo accuracy by about 10 points. With this setting corrected, we store F3Loc in 8-bit integers (int8), which reduces the file from 104 to 27 MB with no measurable loss in accuracy. Accuracy depends strongly on the number of photos the robot takes: F3Loc is correct on 94.6% of 100-photo walks, but on only 40% of 15-photo walks. UnLoc performs better on short walks, but its file is about 12 times larger and each photo requires about 17 times more computation. Even in int8, F3Loc exceeds the fast memory of the two target microcontrollers by a factor of about 25 (GAP9) and 48 (ESP32-P4). The next step is therefore to train a much smaller network that keeps the method of F3Loc and learns from UnLoc as its teacher. Accuracy is measured; memory and speed on the boards are estimates until they are measured.

**Index terms:** visual localization, floorplan, embedded systems, quantization, knowledge distillation, microcontrollers

## I. Introduction

Autonomous robots that operate inside buildings require an accurate estimate of their own position. Outdoors, this estimate is commonly provided by the Global Positioning System (GPS). Indoors, however, satellite signals are severely weakened or blocked \[1\], and an alternative source of position information is needed. Floorplans are a suitable candidate: they are available for most buildings, require little storage, and are unaffected by changes in furniture. Recent methods therefore train neural networks to estimate the position of a camera by relating its images to a floorplan \[2\], \[3\]. This task is known as floorplan-based visual localization.

This work studies two such methods. **F3Loc** \[2\] predicts the distance to the surrounding walls from an image and determines the positions on the floorplan that are consistent with these distances. **UnLoc** \[3\] follows the same principle, but employs a considerably larger network and additionally estimates the uncertainty of each predicted distance.

The size of these networks limits their practical use. The single-photo network of F3Loc has 25.9 million parameters, and that of UnLoc has 305.6 million. In contrast, small drones and home robots, which would benefit considerably from such methods, are battery-powered and carry low-cost boards with limited memory and computing power. Processing the images on a remote server would avoid this limitation, but it introduces three others: dependence on a continuous network connection, additional delay, and privacy concerns, since images of building interiors leave the robot. On-board processing avoids all three, provided that the method is sufficiently small. This work therefore addresses the following question:

> *To what extent can floorplan-based visual localization be compressed and accelerated, and which factors limit it on each target board: memory, speed, and/or accuracy?*

Four target boards are considered: two small computers, the Raspberry Pi 5 and the Jetson Nano, and two microcontrollers, the ESP32-P4 and the GAP9. The original plan specified the newer Jetson Orin Nano; the board currently available is the Jetson Nano.

These boards, or closely related models, are already used in robotics. The Jetson Nano powers NVIDIA’s JetBot, a small educational robot that performs object recognition and collision avoidance \[4\]. The Raspberry Pi 4B, the predecessor of the Raspberry Pi 5, controls the TurtleBot 4, an education and research platform capable of mapping and autonomous navigation \[5\]. The GAP9 has been used for object detection on the Crazyflie nano-drone \[6\]. The ESP32-P4 is more recent; its manufacturer has demonstrated it in a robotic arm that detects and grasps coloured blocks \[7\], but we found no mobile robot based on it. In this work, the boards are evaluated on their own and not mounted on a robot.

The main findings to date are as follows:

1.  **F3Loc is more accurate than its released test scripts indicate.** These scripts leave one setting in training mode. Correcting it, without retraining, raises the accuracy of the single-photo network from 36.6 to 47.0%, and its success rate on 50-photo walks from 70.5 to 85.9%. The networks that use several photos gain about 2 to 5 points. The fusion model is unaffected, because it was already tested correctly (Section VI).

2.  **F3Loc can be compressed by a factor of four without a measurable loss in accuracy.** Storing the network in 8-bit integers (int8) reduces the file from 104 to 27 MB. The success rate on 100-photo walks remains at 94.6%, and the single-photo accuracy changes by 0.3 points, which is within the margin of error (Section VII).

3.  **Accuracy decreases as fewer photos are available.** When the walk is shortened from 100 to 15 photos, the success rate falls from 94.6 to 39.9% for F3Loc and from 97.3 to 65.3% for UnLoc (Section VIII).

4.  **int8 alone is insufficient for the microcontrollers.** F3Loc in int8 needs an estimated 37 MB while running. This is about 25 times the fast memory of the GAP9 (1.5 MB) and 48 times that of the ESP32-P4 (0.77 MB). For UnLoc, the factors are about 300 and 500. The two small computers have sufficient memory, although the margin is small for UnLoc on the Jetson Nano. There, the estimated processing time is the limiting factor for both methods (Section X).

Based on these findings, we discuss how the two methods could be used (Section XI), the design constraints (Section XII), and the next steps (Section XIII).

This draft covers accuracy and compression. The timing harness is the work of the project partner and is not described here.

## II. Related Work

### A. Localization in Floorplans

Classical approaches match laser scans to a map with a probabilistic filter \[8\]. Such a filter considers many possible positions at the same time, assigns a probability to each, and updates these probabilities with every new measurement until one position stands out. A camera can replace the laser. Early camera-based work extracts the edges of the room from the image and compares them with the floorplan \[9\], or learns the filter itself \[10\]. LaLaLoc \[11\] and LASER \[12\] convert both the image and the floorplan into feature vectors, i.e. lists of learned numbers, and search for the position where the two agree best.

**F3Loc** \[2\] predicts the distance to the wall for each image column and compares it with the floorplan. Many recent methods build on this idea. **UnLoc** \[3\] replaces the network with the large depth model Depth Anything V2 \[13\] and additionally predicts the uncertainty of each distance. Other methods add further information to the wall distances: semantic cues, i.e. labels such as wall, window and door \[14\], \[15\], 3D geometry \[16\], or the type of room \[17\]. Some learn to separate correct from incorrect image–floorplan pairs (contrastive learning) \[18\] or refine a first position step by step with a diffusion model \[19\], \[20\]. Another group does not learn wall distances, but relies on wireframes \[21\], geometric shapes \[22\] or a 3D reconstruction \[23\]. PadLoc \[24\] keeps the networks of F3Loc and UnLoc and improves only the matching and the filter.

These papers primarily aim for higher accuracy, and the reported runtimes were obtained on desktop or laptop hardware. The graphics cards include an RTX 3070 Ti (F3Loc), a Quadro RTX 6000 (UnLoc), an RTX 3060 (GALoc) and an RTX 4090 (FreeLoc \[19\]), and SemRayLoc \[14\] was timed on a single processor. PadLoc also times its matching step on a phone, but not the network. UnLoc is tested with smaller versions of its encoder, but only on a desktop graphics card. We found no paper in this group that runs its complete method on an embedded board, or that reports how quantization affects its accuracy.

Two robotics papers are closer to our setting. Lopes et al. \[25\] localize a wheeled robot on a floorplan with a depth network and a particle filter, but describe the free space around the robot rather than single wall distances. Zimmerman et al. \[26\] localize a robot with a camera on board, using a Jetson Xavier AGX together with an Intel NUC computer. Their network detects objects, not walls, and the robot must first add these objects to the floorplan in a separate mapping step. The network is not compressed, and both computers are considerably more powerful than our boards. Winterhalter et al. \[27\] localize tablets on a floorplan, but with a depth camera instead of a network.

### B. Selection of F3Loc and UnLoc

From these methods, F3Loc and UnLoc were selected for three reasons. First, their code and trained weights are public, which allows the published results to be verified before any change is made. Second, both can be evaluated on the same data. Third, they share the same structure: a network predicts wall distances from each photo, and a filter combines the photos of a walk. The network, which accounts for almost all of the stored size, can therefore be compressed on its own, while the filter remains unchanged. The two methods also represent two ends of the design space: F3Loc is comparatively small, whereas UnLoc is large but requires fewer photos.

### C. Localization on Microcontrollers

Localization has already been demonstrated on microcontrollers, but not with a network that predicts wall distances from a camera. Müller et al. \[28\] and Zimmerman et al. \[29\] run Monte Carlo localization, a filter of the type described above, entirely on a GAP9 carried by a nano-drone. Müller et al. use no camera and no neural network; time-of-flight sensors measure the distances to the walls directly. Zimmerman et al. do use a floorplan, but the distances are again measured by time-of-flight sensors. Their neural network only detects objects such as doors and tables, and these objects must first be marked in the floorplan by hand. In our case, the camera and the network replace the distance sensor, and an unmodified floorplan is sufficient.

Other systems on the same chip solve different tasks. NanoSLAM \[30\] builds a map from time-of-flight sensors. LEVIO \[31\] tracks motion from a camera and an inertial sensor at 20 frames per second, without a neural network. TinyDEVO \[32\] tracks motion from an event camera with a compressed neural network at about 1.2 frames per second. MiND-SLAM \[33\], published in December 2026, builds a map with a neural network at 1.9 frames per second and is evaluated on recordings with colour and depth. These systems determine how the robot has moved or what its surroundings look like. They do not determine where the robot is on an existing floorplan.

### D. Small Depth Networks

A depth network estimates from a photo how far away the visible surfaces are. F3Loc and UnLoc are specialized depth networks: they estimate only the distance to the walls, with one value per image column. They are not small, however. Work on small depth networks is therefore relevant, because it shows how far such networks can be reduced and how this can be achieved.

*What fits on a microcontroller.* µPyD-Net \[34\] was designed for microcontrollers. It has only about 0.1 million parameters, over 200 times fewer than F3Loc, and processes a very small image of 48×48 pixels. Nadalini et al. \[35\] later ran it on the GAP9 and also trained it further on the chip with data from a new environment, which reduced its depth error there from 4.9 to about 0.5 m. This shows that depth can be estimated on our target chip, and that adaptation to a new environment can be decisive.

*How a small network can learn from a large one.* ZipDepth \[36\] is a compact depth network with 6.1 million parameters. It is the *student*. Its *teacher* is Depth Anything V2 Large, which has about 55 times more parameters. The teacher first estimates the depth of about 14 million photos, and ZipDepth is then trained to reproduce these estimates. The student is less accurate than its teacher, but reaches 77 frames per second on a Jetson Orin NX in fp16. This is directly relevant here, because UnLoc uses the same Depth Anything V2 Large as its encoder. ZipDepth was not used for localization or run on a microcontroller, but it demonstrates that this teacher can train a much smaller network. Section XIII builds on this.

### E. Network Compression

*Quantization* stores numbers with fewer bits; int8 is standard practice \[37\]. Recent work stores the weights of depth networks with only 4 bits \[38\], including on the GAP9 \[39\], but evaluates depth error rather than localization. Section VII explains why we use 8 bits. *Knowledge distillation* trains a small network to reproduce the output of a larger one \[40\]. For indoor localization, both techniques were studied on radio signals for models intended for microcontrollers \[41\], where distillation provided little gain. Whether it is beneficial for floorplan-based localization remains an open question.

### F. Research Gap

Table I positions this work relative to the closest publications. Each component exists individually: localization on floorplans with a camera, localization on a microcontroller with distance sensors, and small depth networks. Localization on a floorplan with a camera has also been run on a larger embedded computer, but by means of objects that must first be added to the map \[26\]. In a search covering 2015 to December 2026, we found no published work that predicts wall distances from a camera, matches them with an unmodified floorplan, and measures what it costs in accuracy, memory and speed to fit such a method on small boards. This combination, together with the measurements, constitutes the contribution of this work.

**Table I.** Closest related work and the gap addressed by this thesis

| Work                                | What it does                       | Map it is given     | Camera only             | Network predicts wall distances | Network compressed | Runs on                          |
|:------------------------------------|:-----------------------------------|:--------------------|:------------------------|:--------------------------------|:-------------------|:---------------------------------|
| F3Loc \[2\], UnLoc \[3\]            | finds the position                 | floorplan           | ✓                       | ✓                               | no                 | desktop                          |
| DisCo-FLoc \[18\], SemRayLoc \[14\] | finds the position                 | floorplan           | ✓                       | ✓                               | no                 | desktop                          |
| GALoc \[21\], Z-FLoc \[22\]         | finds the position                 | floorplan           | ✓                       | no                              | no                 | desktop                          |
| PadLoc \[24\]                       | finds the position                 | floorplan           | ✓                       | ✓                               | no                 | laptop; matching also on a phone |
| Lopes et al. \[25\]                 | finds the position                 | floorplan           | ✓                       | free space                      | not checked yet    | not checked yet                  |
| Zimmerman et al. 2023 \[26\]        | finds the position                 | floorplan + objects | ✓                       | no (objects)                    | no                 | Jetson Xavier AGX + Intel NUC    |
| Zimmerman et al. 2024 \[29\]        | finds the position                 | floorplan + objects | no (+ distance sensors) | no (objects)                    | ✓                  | GAP9                             |
| Müller et al. \[28\]                | finds the position                 | measured map        | no (distance sensors)   | no network                      | no network         | GAP9                             |
| LEVIO \[31\]                        | tracks motion                      | none                | no (+ inertial sensor)  | no network                      | no network         | GAP9                             |
| TinyDEVO \[32\]                     | tracks motion                      | none                | event camera            | no                              | ✓                  | GAP9                             |
| MiND-SLAM \[33\]                    | builds a map                       | none                | no (+ depth)            | no                              | ✓                  | GAP9                             |
| DIAPASON \[39\]                     | classifies images, estimates depth | none                | ✓                       | no                              | ✓                  | GAP9                             |
| ZipDepth \[36\]                     | estimates depth                    | none                | ✓                       | no                              | ✓ (distilled)      | Jetson, phone                    |
| **This work**                       | **finds the position**             | **floorplan**       | ✓                       | ✓                               | ✓                  | **4 small boards (planned)**     |

✓: yes. *Floorplan + objects:* objects such as doors must first be added to the floorplan. *Measured map:* a map made by measuring the environment. *Distance sensors:* time-of-flight sensors, which measure how long light takes to reach a wall and return. *Event camera:* reports only changes in brightness instead of full images. *Estimates depth:* estimates how far away every visible surface is. “Desktop” indicates that no embedded results were found. For this work, compression is measured on Colab; the board measurements are pending.

## III. Localization Pipelines

Fig. 1 shows five versions of the pipeline: (a) F3Loc and (b) UnLoc as published, (c) F3Loc and (d) UnLoc after our conversion to int8, and (e) the next version, which combines the two: it keeps the method of F3Loc and learns from UnLoc. All five follow the same steps: photo, wall distances, matching, filter, and position. They differ mainly in the network. The next version is explained step by step in Section XIII-A.

<p align="center"><img src="figures/fig1.png" alt="Fig. 1" width="900"></p>

*Fig. 1. The two published pipelines, our int8 versions of both, and the next version. In all versions, the network processes one photo at a time, and the filter combines the photos of a walk. Blue: the network. Orange and dashed: not built yet. Version (d) is evaluated live, i.e. without the final correction of (b).*

### A. From a Photo to Wall Distances

F3Loc was released with several networks, which use one photo, four photos, or a combination of both. This work uses the single-photo network, because it is a single network and therefore the easiest to fit on a small board. F3Loc (Fig. 1a) processes the photo with a ResNet-50 \[42\]. For each of 40 image columns, an attention step then collects the features that indicate the distance to the wall. The network does not output a distance directly. Instead, it assigns a probability to each of 128 candidate distances between 0.1 and 15 m and returns their weighted average.

UnLoc (Fig. 1b) uses the much larger Depth Anything V2 encoder without retraining it, and trains only a small final part of 1.2 million parameters. It outputs a distance and an uncertainty for each column.

### B. Floorplan Representation and Matching

The camera images are matched against the 2D floorplan, but not against the drawing itself. The floorplan is stored as an image seen from above, in which one pixel corresponds to 1 cm and which shows only walls and free space. This image is converted once, before the robot starts, into a table. For positions every 10 cm, and for 36 headings (every 10°) at each position, the table contains the distance to the nearest wall in that direction. It occupies 0.7 to 4.1 MB for each of our test buildings.

A photo and a floorplan cannot be compared directly, but wall distances can. The 40 distances predicted by the network are therefore reduced to 11 rays, 10° apart, and compared with the table at every position and heading. The smaller the total difference, the more likely the position. UnLoc divides each difference by its uncertainty, so that uncertain rays have less influence.

No laser is used. A laser scanner would measure the distances to the walls directly; here, the camera and the network take its place and act as a virtual laser scanner.

### C. Filter

Several positions can be consistent with a single photo. A filter therefore combines the photos of a walk: it maintains a probability for every position and heading, shifts it according to the movement of the robot, and multiplies it with each new match. Incorrect positions become inconsistent with later photos and lose probability. In the tests of both methods, the filter is given the *true* movement between two photos. A real robot only has an estimate of this movement, as discussed in Section XIV.

### D. Output Representation

For each photo, the output is a pose of three numbers: the position $x$ and $y$ in metres on the floorplan, and the heading, i.e. the direction in which the camera points. The pose is the position and heading with the highest probability, so it has the same resolution as the table: 10 cm and 10°. In our tests, the poses are saved in result files together with the true poses.

Two further results are kept in memory while the method runs: the wall distances of the current photo (40 values, and 40 uncertainties for UnLoc), and the probability map of the filter. The map has one value for every position and heading, so it has as many entries as the floorplan table. The pose itself needs almost no memory, but on a microcontroller the map and the table both have to be accommodated in addition to the network.

### E. UnLoc’s Final Step

At the end of a walk, UnLoc takes its last position, proceeds backwards through the last 10 photos, and corrects these 10 positions jointly. This raises its reported success rate on 15-photo walks from 65.3 to 81.3%. The earlier positions are thereby corrected with photos taken later, and are more accurate than what the robot could have known at that moment. We therefore compare with the version without this step, referred to as *live*.

## IV. Evaluation Method

A position is considered *correct* if it lies less than 1 m from the true position. Two metrics are reported:

- **After a walk:** the share of walks whose last 10 positions are all correct (SR@1m in the original papers), also called the success rate. This metric is closest to the operation of a real robot.

- **From one photo:** the share of single photos that yield a correct position (R@1m), also called the single-photo accuracy. This metric evaluates the network alone on many more samples, and is therefore the most sensitive to small losses.

All tests use the Gibson floorplan data released with F3Loc, which contains simulated homes, on its nine official test scenes. Single photos are taken from a set with mostly forward motion (2,007 samples) and a set with general motion (4,014 samples). There are 37, 78, 111, 200 and 268 walks of 100, 50, 35, 20 and 15 photos, respectively. Values such as ±2.1 denote 95% intervals. Differences are computed on the same photos or walks. All experiments were run on a Tesla T4 on Google Colab.

## V. Reproduction of the Two Methods

Before any modification, the correctness of our setup had to be verified. Both methods were run with the authors’ code and released weights (Table II). For F3Loc, all 26 comparable values agree within 0.1 points. For UnLoc, all 10 success rates are identical to those in the paper.

**Table II.** Reproduction: our results and the published results (% correct)

| Method                    | Test            | Ours | Paper |
|:--------------------------|:----------------|:----:|:-----:|
| F3Loc, one photo          | forward motion  | 36.6 | 36.6  |
| F3Loc, four photos        | forward motion  | 45.2 | 45.2  |
| F3Loc, one photo          | general motion  | 33.6 | 33.7  |
| F3Loc, fusion             | general motion  | 44.4 | 44.5  |
| F3Loc, one photo + filter | 100-photo walks | 89.2 | 89.2  |
| F3Loc, fusion + filter    | 100-photo walks | 94.6 | 94.6  |
| UnLoc, live               | 100-photo walks | 97.3 | 97.3  |
| UnLoc, live               | 15-photo walks  | 65.3 | 65.3  |
| UnLoc, with final step    | 15-photo walks  | 81.3 | 81.3  |

The original plan specified the Structured3D data. However, the F3Loc authors released weights and test scripts for Gibson only, and Gibson was therefore used instead.

One observation is particularly relevant for small boards. From one photo, even the most accurate released F3Loc model is correct in less than half of the cases. After 100 photos, it is correct on 94.6% of walks. **The filter is therefore an essential part of the system.**

## VI. Effect of the Batch Normalization Setting on F3Loc

During the conversion of F3Loc for the boards, the converted network proved *more* accurate than the original. Since a converted copy should not outperform its source, we investigated the cause and traced it to a single setting: whether batch normalization, a common building block of neural networks, runs in *training mode* or in *evaluation mode* while the network is tested. The authors’ released test scripts use training mode for the single-photo network. The usual choice for testing is evaluation mode, which we use.

### A. Description of the Setting

Batch normalization \[43\] rescales the values inside the network with an average and a spread. The two modes differ in where these come from:

- **Training mode (used by the authors’ scripts):** they are computed from the photos being processed at that moment. During testing, this is the single sample being tested.

- **Evaluation mode (our correction):** they are taken from a running record that the network collected over the training photos.

In PyTorch, the mode is selected with one command, `.eval()`. F3Loc’s released scripts call it only for the fusion model, so the single-photo, four-photo and switching networks remain in training mode. The paper itself does not state which mode was used.

Training mode during testing is comparable to grading on a curve with only one student in the class: whether the photo is unusual can no longer be determined. We consider this the explanation for the loss. It is consistent with the results, since the network that uses only one photo loses the most, but it has not been proven.

### B. Effect of the Correction

The authors’ scripts were run again with only this setting changed (Fig. 2). The single-photo network gains 10.5±2.1 points on forward motion and 9.9±1.5 points on general motion, and improves in all nine test scenes. On 100-photo walks, the number of successful walks increases from 33 to 35 of 37.

<p align="center"><img src="figures/fig2.png" alt="Fig. 2" width="760"></p>

*Fig. 2. F3Loc’s four released networks on the general-motion set (4,014 samples). Fusion already uses evaluation mode in the released scripts. “Switching” picks one or four photos by a simple rule.*

### C. Justification of Evaluation Mode

A higher score alone would not justify a change. Evaluation mode is used for the following reasons:

- **It is the intended way to test batch normalization.** The original paper uses averages from training, so that a result depends only on its own input \[43\].

- **The authors use it themselves** for the fusion model. The comment in their script states that this is needed.

- **Their training framework also uses it** each time it validates the network during training \[44\].

- **It uses no information from the test data.** The weights are identical, and the averages originate from training photos only.

- **The improvement is not due to chance.** Our run of the released scripts yields the published 36.6%. Changing only this setting yields 47.0%, and averages recomputed from 256 training photos yield 47.8%.

The released scripts are not defective: they run, and they produce the numbers in the paper. The setting is probably an oversight, since it lowers the authors’ own score, but the authors have not confirmed this. UnLoc’s test script also leaves its small trained part in training mode. Evaluation mode has not been tested there, so comparisons with corrected F3Loc may slightly favour F3Loc.

### D. Implications

- **The accuracy gain has no cost.** No retraining is required.

- **The reference changes.** A compressed network at 42% appears better than 36.6%, but represents a loss compared with 47.0%.

- **Two networks may become unnecessary.** One corrected network performs about as well at 1 m as the fusion model, which uses three. Fusion remains better at 10 cm (14.2 against 9.2% on forward motion).

The paper and its supplementary text do not mention this setting. Because the released scripts reproduce the published numbers, those numbers were most likely obtained with it. We found no earlier report of this effect: the F3Loc issues we checked on GitHub do not mention it, and DisCo-FLoc \[18\] still lists 36.6%. It should be noted that the networks inside the fusion model have different weights from those released alone. The comparison therefore concerns the released models, and does not imply that fusion provides no benefit.

For compression, we use the version with the recomputed averages (47.8%), referred to as *corrected F3Loc* in the following.

## VII. Compression of F3Loc

A neural network consists of a large set of numbers. Each can be stored in 4 bytes (fp32), 2 bytes (fp16) or 1 byte (int8). In int8, every value is rounded to one of 255 steps. The step size is fixed in advance from sample photos: large steps cover large values but round coarsely, whereas small steps cut off large values.

### A. Conversion to fp16

The file size is halved to 52 MB. The single-photo accuracy is 47.7%, and 35 of 37 walks succeed. No measurable loss is observed.

### B. Conversion to int8 and Its Failure

In the first int8 version, single-photo accuracy fell from 47.8 to 5.8%, and only 1 of 37 walks succeeded. On 32 test photos, the network produced only 31 different distances. To locate the cause, one part at a time was stored in int8 (Table III). Almost all of the damage originates in the small final part of the network: the attention, and the choice among 128 distances.

**Table III.** Effect of int8 on the parts of F3Loc (error of the wall distances on training photos, m)

| Stored in int8                         |  Average  | 95% are below |
|:---------------------------------------|:---------:|:-------------:|
| Everything                             |   0.96    |     2.92      |
| Only the attention                     |   0.87    |     2.23      |
| Only the choice of distance            |   0.27    |     0.56      |
| All but the last part, step size from: |           |               |
| largest value                          |   0.137   |     0.437     |
| 99.99th percentile                     |   0.031   |     0.105     |
| **smallest rounding error**            | **0.028** |   **0.093**   |

### C. Mixed-Precision Solution

The final part is kept in fp32 (Fig. 1c), which adds about 0.2 MB, and the step size with the smallest rounding error on training photos is selected. The single-photo accuracy returns to 47.5%, a change of −0.3±1.2 points, and 35 of 37 walks succeed. **The file size is reduced from 104 to 27 MB, with no measurable loss in accuracy.**

### D. Why 8 Bits Rather than 4

Storing the weights with 4 bits instead of 8 would halve them again. We used 8 bits first for two reasons. First, by our calculation, 4 bits would not solve the memory problem. The weights would shrink from about 26 to 13 MB, while the 11 MB of intermediate results would remain, because they are normally kept in 8 bits. The total of about 24 MB would still be about 16 times the fast memory of the GAP9 and 31 times that of the ESP32-P4. Second, only one of our four boards has clear hardware support for it. The GAP9 accelerator accepts weights of 2 to 8 bits \[39\], whereas the ESP32-P4 library offers 8 and 16 bits \[45\], and the graphics unit of the Jetson Nano has no hardware support even for int8. The same network would therefore run with 8 bits on the ESP32-P4 and could use 4-bit weights on the GAP9. The latter is an option for the small network of Section XIII: networks trained for this purpose lost at most 0.81 points between 8 and 4 bits on classification and segmentation tasks \[39\]. Because the figures above are calculated, an experiment is planned to measure the size and the accuracy of F3Loc with 4-bit weights.

### E. Effect of the Photo Size

Smaller photos require less memory and computation, but the accuracy of F3Loc collapses without retraining (Fig. 3). At 320×240, it predicts walls about 1.6 times too far away. This suggests that it judges distance partly by the apparent size of objects: in a smaller photo everything looks smaller, and therefore farther away.

This result must be interpreted with care. It shows that a network trained on 640×480 photos cannot be used with smaller ones. It does not show whether a network *trained* on smaller photos would reach a sufficient accuracy, because that has not been tested. The test was carried out with F3Loc only; UnLoc has not been tested with smaller photos. The photo size of the next network is therefore left open (Section XIII-C).

<p align="center"><img src="figures/fig3.png" alt="Fig. 3" width="760"></p>

*Fig. 3. Corrected F3Loc on smaller photos, without retraining (full precision).*

## VIII. Effect of the Number of Photos on Accuracy

**Accuracy decreases as the robot takes fewer photos.** Since a robot should not need 100 photos to determine its position, walks of 15 to 100 photos were tested (Fig. 4, Table IV). The success rate of corrected F3Loc falls from 94.6% at 100 photos to 85.9% at 50, 62.2% at 35 and 39.9% at 15. UnLoc decreases more slowly, from 97.3 to 65.3%.

The reason is that a single photo is often consistent with several positions, and each additional photo excludes some of them. The more accurate the predicted distances, the fewer photos are needed.

<p align="center"><img src="figures/fig4.png" alt="Fig. 4" width="760"></p>

*Fig. 4. Success rate against the number of photos in the walk.*

**Table IV.** Differences on the same walks (points, ±95%)

| Photos in the walk       |      50       |      35       |      15       |
|:-------------------------|:-------------:|:-------------:|:-------------:|
| Corrected - released   | +15.4±8.0 | +6.3±6.7  | +11.6±5.2 |
| int8 - corrected       | −2.6±3.5  | +0.9±1.8  | +0.4±2.4  |
| Fusion - corrected     | −1.3±5.6  | +7.2±5.4  | +1.9±4.2  |
| UnLoc live - corrected | +6.4±6.5  | +26.1±8.2 | +25.4±5.8 |

- **int8 causes no measurable loss in accuracy at any walk length.**

- **Short walks are the main weakness of F3Loc.** From 50 photos onwards, there is no clear difference between F3Loc and the 12 times larger UnLoc. At 35 photos or fewer, UnLoc is about 25 points better.

F3Loc is therefore suitable for a robot that can take about 50 photos. With fewer photos, more accurate distance estimates are required.

We also identified a probable typographical error in the UnLoc paper. It lists 94.6% for F3Loc fusion on 50-photo walks, whereas we obtain 84.6%. With 78 walks, 94.6% is not a possible result, while 84.6% corresponds to exactly 66 walks. The authors have not confirmed this.

## IX. Compression of UnLoc

Because UnLoc performs better on short walks, it was compressed as well. Fewer experiments have been completed than for F3Loc (Table VIII), partly because the available free GPU time was exhausted.

**Conversion to int8 is largely successful.** As for F3Loc, the small final part is kept in full precision (Fig. 1d). The file size is reduced from 1.2 GB to 315 MB. Table V shows that the loss grows as the walk becomes shorter. On walks of 20 photos or more, the decreases are too small to be statistically certain. On 15-photo walks, int8 loses 4.1±3.6 points: 18 walks fail that succeeded before, and 7 succeed that failed before. This is the first walk length at which the loss is measurable. With UnLoc’s final step, the loss on 15-photo walks is only 1.1±3.4 points (80.2 against 81.3%), because the step corrects some of the errors. From one photo, the decrease is clear, and the average distance error increases from 0.25 to 0.32 m. The int8 version of UnLoc therefore loses accuracy where UnLoc is most useful, on short walks.

**Table V.** UnLoc (live) before and after int8 (% correct)

| UnLoc            | After a walk of this many photos 100 |   50   |   35   |   20   |       15        | One photo |
|:-----------------|:------------------------------------:|:------:|:------:|:------:|:---------------:|:---------:|
| fp32 (1.2 GB)    |                 97.3                 |  92.3  |  88.3  |  70.5  |      65.3       |   64.7    |
| int8 (315 MB)    |                 97.3                 |  91.0  |  85.6  |  68.0  |      61.2       |   58.0    |
| Difference       |                 0.0                  | −1.3 | −2.7 | −2.5 | **−4.1** |  −6.7   |
| ±95% |                  –                   |  2.5   |  3.0   |  4.3   |       3.6       |     –     |

Live, i.e. without UnLoc’s final step. Bold: a loss larger than its 95% interval. A dash means not computed. UnLoc’s one-photo result is based on other photos than F3Loc’s, so the two cannot be compared.

**Conversion to fp16 was not successful.** The first fp16 version produced no valid numbers. This is important because fp16 is the preferred format for the Jetson Nano, whose graphics unit has no int8 hardware. Every step inside the network was examined. No single value is too large, but two averages each add up 1,200 values, and these sums reach about 83,000 and 12 million, whereas fp16 is limited to 65,504. This is the likely cause. Our correction divides by 64 before the addition, which leaves the result mathematically unchanged. It has yet to be tested on a GPU.

## X. Limiting Factors on Each Board

For each board, memory is examined first, followed by speed, because a method that does not fit in memory cannot run at any speed. This was done for both methods (Table VI). The memory required while running comprises the network and the intermediate results of its layers; for F3Loc in int8, this is about 26+11=37 MB.

**Table VI.** Accuracy, file size and memory of both methods (accuracy and file size measured, memory while running estimated)

| Version                               | File (MB) | Correct after a walk of (%) 100 |    50    |    15    | Correct from one photo (%) | Memory (MB) | Factor above the fast memory of ESP32-P4 (0.77 MB) |   GAP9 (1.5 MB) |
|:--------------------------------------|----------:|:-------------------------------:|:--------:|:--------:|:--------------------------:|:-----------:|---------------------------------------------------:|----------------:|
| F3Loc as released, fp32               |       104 |              89.2               |   70.5   |   28.4   |            36.6            |    ≈148     |                                       ≈190× |    ≈100× |
| F3Loc corrected, fp32                 |       104 |              94.6               |   85.9   |   39.9   |            47.8            |    ≈148     |                                       ≈190× |    ≈100× |
| F3Loc corrected, fp16                 |        52 |              94.6               |    –     |    –     |            47.7            |     ≈74     |                                        ≈96× |     ≈49× |
| **F3Loc corrected, int8**             |    **27** |            **94.6**             | **83.3** | **40.3** |          **47.5**          |   **≈37**   |                                    **≈48×** | **≈25×** |
| F3Loc corrected, int8, 320×240 |        27 |              16.2               |    –     |    –     |            8.8             |     ≈29     |                                        ≈38× |     ≈19× |
| UnLoc, fp32                           |      1225 |              97.3               |   92.3   |   65.3   |           (64.7)           |    ≈1700    |                                      ≈2200× |   ≈1100× |
| UnLoc, int8                           |       315 |              97.3               |   91.0   |   61.2   |           (58.0)           |    ≈400     |                                       ≈500× |    ≈300× |

A dash means not tested or not finished. UnLoc’s one-photo results are in brackets because they are based on other photos than F3Loc’s and cannot be compared with them.

<p align="center"><img src="figures/fig5.png" alt="Fig. 5" width="760"></p>

*Fig. 5. Memory of both methods compared with the fast memory of the two microcontrollers. To fit, a mark has to lie on or to the left of the dashed line.*

**The microcontrollers are limited by memory.** In int8, F3Loc still exceeds the fast memory by a factor of about 25 on the GAP9 and 48 on the ESP32-P4. For UnLoc, the factors are about 300 and 500 (Fig. 5). The 27 MB file of F3Loc alone is far larger than this memory. Reading it in parts from slower storage might be possible, but processing one photo would still take at least 5 s on the GAP9 and 16 s on the ESP32-P4.

**The two small computers are limited by speed.** Both methods fit into their memory, but they are slow (Table VII). The estimates scale published speeds of similar networks on each board to the size of our networks.

**Table VII.** Memory and time per photo on each board (estimates)

| Board          | Memory     | F3Loc             | UnLoc          | Limit      |
|:---------------|:-----------|:------------------|:---------------|:-----------|
| Raspberry Pi 5 | 8 GB       | ≈0.2 s (int8)     | ≈4–15 s (int8) | **speed**  |
| Jetson Nano    | 4 GB* | ≈0.3–0.6 s (fp16) | ≈6–10 s (fp16) | **speed**  |
| ESP32-P4       | 0.77 MB    | does not fit      | does not fit   | **memory** |
| GAP9           | 1.5 MB     | does not fit      | does not fit   | **memory** |

*To be confirmed. For the microcontrollers, the fast on-chip memory is given.

In summary, storing numbers with fewer bytes is not sufficient, and smaller photos fail without training. The remaining option is a smaller network, which has to be trained. The floorplan table must be reduced as well: it occupies 0.7 to 4.1 MB for each of the nine test buildings, and the probability map of the filter needs about the same amount again (Section III-D).

## XI. Comparison of F3Loc and UnLoc

Table VIII compares the results for the two methods. Neither method is superior in all respects.

**Table VIII.** Comparison of F3Loc and UnLoc

|                                           | F3Loc (corrected)                                                                      | UnLoc (live)                                                         |
|:------------------------------------------|:---------------------------------------------------------------------------------------|:---------------------------------------------------------------------|
| Parameters; operations per photo          | **25.9 million; 41 billion**                                                           | 305.6 million; 712 billion                                           |
| Smallest working file                     | **27 MB** (int8)                                                                       | 315 MB (int8)                                                        |
| Accuracy loss in int8                     | **none measurable**                                                                    | 0 to 3 points on longer walks, 4 on 15-photo walks, 7 from one photo |
| 100-photo and 50-photo walks              | 94.6% and 85.9%                                                                        | 97.3% and 92.3% (no clear difference)                                |
| 35-photo and 15-photo walks               | 62.2% and 39.9%                                                                        | **88.3% and 65.3%**                                                  |
| Jetson Nano, time per photo (estimate)    | **≈0.3–0.6 s**                                                                         | ≈6–10 s                                                              |
| Time to determine its position (estimate) | **≈15–30 s** for 50 photos (86%)                                                       | ≈3.5–6 min for 35 photos (88%)                                       |
| Provides an uncertainty                   | no                                                                                     | **yes**                                                              |
| Experiments done                          | reproduction, BatchNorm check, fp16, int8 with its causes, smaller photos, short walks | reproduction, short walks, int8                                      |
| Still open                                | boards, training                                                                       | fp16, BatchNorm check, smaller photos, boards                        |

The strength of UnLoc is that it requires fewer photos. On a small board this advantage disappears, because each photo takes considerably longer to process. On the Jetson Nano, F3Loc would process 50 photos in about 15 to 30 s. UnLoc would need 35 photos for a similar accuracy, which would take 3.5 to 6 minutes. This assumes that fp16 preserves the accuracy, which has not yet been tested for these walks.

UnLoc is also difficult to compress further. Its encoder contains more than 99% of its parameters and is the component responsible for its accurate distances. To fit a microcontroller, this encoder would have to be replaced, and the result would no longer be UnLoc.

These results lead to three next steps.

**First: continue with F3Loc.** It is smaller and faster, shows no measurable loss in int8, and most of its experiments are complete. It can be deployed on the two small computers without further changes. The microcontrollers require the smaller network of Section XIII, which retains the method of F3Loc.

**Second: use UnLoc as a teacher.** A teacher is needed only during training and never runs on the robot, so its size is not a limitation (Section XIII). For this purpose, UnLoc only has to work at full size, which it does.

**Third: make UnLoc itself smaller.** At a later stage, UnLoc’s encoder could be replaced with the small version of Depth Anything V2 \[13\]. This version has 24.8 million parameters, about as many as F3Loc, and is already supported by UnLoc’s code. We calculate about 69 billion operations per photo, ten times fewer than at present but still more than F3Loc. We expect it to need fewer photos than F3Loc, but more time for each one. The UnLoc paper supports the first point: in a real building, on 50-photo walks and without the final step, UnLoc succeeded on 54.2% of walks with the small encoder and 75.0% with the large one, compared with 16.7% for F3Loc \[3\]. It would suit the two small computers, not the microcontrollers. It would be worth continuing only if it outperforms F3Loc on short walks at a similar size.

## XII. Design Constraints

Before a network is selected, the requirements it must satisfy are defined. Our results lead to three constraints:

**Memory.** On the microcontrollers, the network, the intermediate results of its layers, the floorplan table and the probability map of the filter should fit in fast memory: 1.5 MB on the GAP9 and 0.77 MB on the ESP32-P4. Anything that does not fit has to be placed in slower memory.

**Speed.** The time limit per photo has not been fixed yet. Limits of 33 ms and 100 ms are considered; the choice is still to be made.

**Accuracy.** Accuracy depends on the network *and* on the number of photos. A single photo is not sufficient: even corrected F3Loc is correct in only 47.8% of cases. We therefore always combine the photos of a walk, and use walks of about 50 photos (85.9%) as the operating point for F3Loc. This links accuracy to speed: the time needed to determine a position is the number of photos multiplied by the time per photo. With 50 photos, a limit of 100 ms results in 5 s, and a limit of 33 ms in about 1.7 s.

These three constraints conflict with one another. A smaller network reduces memory and time, but predicts less accurate distances and therefore requires more photos. Table IX lists possible targets, which are still to be agreed.

**Table IX.** Possible targets for the next network (to be agreed)

| Constraint     | Possible target           | F3Loc in int8 today     |
|:---------------|:--------------------------|:------------------------|
| Memory (GAP9)  | at most 1.5 MB            | ≈37 MB                  |
| Time per photo | at most 100 ms (or 33 ms) | ≈0.2 s (Raspberry Pi 5) |
| 50-photo walks | at least 80% correct      | 83.3%                   |
| 15-photo walks | at least 40% correct      | 40.3%                   |

## XIII. Next Steps

This section describes the next steps. None of them has been carried out yet, and they may change as results become available.

### A. Next Version of the Pipeline

Fig. 1e shows the next version of the pipeline. Two phases must be distinguished: training, which takes place once on a computer, and operation on the robot.

*On the robot,* each photo passes through the following steps:

1.  **Photo.** The photo is reduced to a size that is still to be chosen (Section XIII-C).

2.  **Small network.** MobileNetV3-Small, stored in int8, replaces ResNet-50 and extracts the image features.

3.  **Attention and distances.** These two parts keep the form they have in F3Loc and remain in full precision. They convert the features into 40 wall distances.

4.  **Matching.** The distances are compared with a smaller floorplan table, described below.

5.  **Filter and position.** The filter combines the photos of the walk. An approximate position is available first and is refined while time remains.

*During training,* the small network is the student and UnLoc is the teacher:

1.  UnLoc processes every training photo once, at its full size. Its 40 distances and 40 uncertainties are stored.

2.  The student processes the same photo at the smaller size and predicts its own 40 distances.

3.  These are compared with the true distances and with those of UnLoc. The differences form the training error (Section XIII-D).

4.  All three parts of the student, i.e. the small network, the attention and the choice of distances, are adjusted to reduce this error. This is what the three arrows from the teacher in Fig. 1e represent. UnLoc itself does not change.

The steps are repeated over all training photos. Afterwards, UnLoc is no longer needed: only the student is copied to the robot.

*Smaller floorplan table.* The current table stores a distance in 4 bytes for every 10 cm and 10°. Two reductions are possible. Storing each distance in 1 byte makes the table 4 times smaller, and a spacing of 20 cm instead of 10 cm makes it another 4 times smaller. The largest table of our test buildings would shrink from 4.1 to about 0.26 MB. The probability map, with 2 bytes per value on the same 20 cm grid, would need about 0.51 MB. Together, this is about 0.77 MB for the largest building and 0.13 MB for the smallest, compared with the 0.7 MB that remain on the GAP9 if 320×240 photos are used. These values are calculated; the effect on accuracy has to be tested.

### B. Design Decisions

- **Memory requires a small network and favours small photos.** Table X lists the candidates. With 320×240 photos in int8, MobileNetV3-Small \[46\] would need about 0.8 MB. This would leave about 0.7 MB on the GAP9 for the floorplan table and the probability map together, and would slightly exceed the fast memory of the ESP32-P4.

- **Speed leads to the same choice.** By our estimate, both MobileNetV3 versions could meet 100 ms on the GAP9, and the small version could also meet 33 ms.

- **Accuracy requires training,** because smaller photos and new networks do not work without it.

- **The final part remains in full precision,** because int8 severely degrades it (Section VII).

**Table X.** Candidate networks in int8, 320×240 photos (estimates; none is trained yet)

| Network               | Weights (MB) | In total (MB) | ESP32-P4 time | GAP9 time |
|:----------------------|:------------:|:-------------:|:-------------:|:---------:|
| ResNet-50 (F3Loc)     |      26      |      29       |     ≈4 s      |  ≈1.3 s   |
| ResNet-18, to layer 3 |     3.1      |      5.3      |    ≈0.9 s     |  ≈0.3 s   |
| MobileNetV3-Large     |     1.0      |      2.5      |    ≈0.12 s    |  ≈36 ms   |
| MobileNetV3-Small     |     0.3      |      0.8      |    ≈32 ms     |  ≈10 ms   |

Times assume that the network fits in memory.

### C. Choice of the Photo Size

The photo size cannot be fixed yet, because memory and accuracy point in opposite directions. Table XI shows what each size would cost for MobileNetV3-Small. The weights do not depend on the photo size, but the intermediate results and the computation grow with the number of pixels.

**Table XI.** Photo sizes for MobileNetV3-Small in int8 (estimates), and the accuracy of corrected F3Loc without retraining (measured)

|                           | 320×240 | 480×360 | 640×480 |
|:--------------------------|:--------------:|:--------------:|:--------------:|
| Memory, network only      |    ≈0.8 MB     |    ≈1.5 MB     |    ≈2.5 MB     |
| Left on the GAP9 (1.5 MB) |    ≈0.7 MB     |      none      |  does not fit  |
| Time per photo, GAP9      |     ≈10 ms     |     ≈24 ms     |     ≈42 ms     |
| F3Loc, 100-photo walks    |     13.5%      |     73.0%      |     94.6%      |
| F3Loc, one photo          |      8.7%      |     27.6%      |     47.8%      |

There are reasons to expect that training will recover part of the loss. The main error at 320×240 is systematic, since distances are too large by a similar factor, and a network trained at that size can learn the correct scale. Depth networks have also been trained successfully on much smaller photos, down to 48×48 pixels \[34\], although not for localization. This is an expectation, not a result. The size is therefore chosen in three steps:

1.  **Test without training.** The predicted distances are divided by a constant factor determined on training photos. This shows how much of the loss is due to the wrong scale and how much to missing detail.

2.  **Training at three sizes.** The same network is trained at 640×480, 480×360 and 320×240, and tested on walks of all lengths.

3.  **Decision.** The smallest size that meets the accuracy targets of Table IX is chosen. If only a larger size meets them, the photo has to be processed in parts or slower memory has to be used on the microcontrollers. The two small computers have enough memory for all three sizes.

UnLoc is not affected as the teacher, because it always processes the full-size photo. Smaller photos would be tested with UnLoc itself only when its smaller version is developed (Section XI).

### D. Knowledge Distillation with UnLoc as the Teacher

The small network is to be trained with *knowledge distillation* \[40\]. The small network, called the student, learns from the true distances and from the predictions of a larger network, called the teacher. UnLoc appears more suitable as the teacher than F3Loc for three reasons:

- **It performs better where F3Loc is weak.** On walks of 35 photos or fewer, it is about 25 points ahead. F3Loc cannot provide this knowledge.

- **Its predictions have the same form.** Both networks output 40 distances per photo, so the student can learn from them directly.

- **It provides uncertainties.** The student can give less weight to predictions about which the teacher is uncertain.

As a starting point, the training error would consist of three terms,

$$
\mathcal{L}=\underbrace{\|\hat d-d\|_1}_{\text{true distances}}+\alpha\underbrace{\big(1-\cos(\hat d,d)\big)}_{\text{shape of the room}}+\beta\underbrace{\sum_{i}\frac{|\hat d_i-d^{T}_i|}{b^{T}_i}}_{\text{teacher}}.
$$

Here $\hat d$ denotes the student’s distances, $d$ the true distances, and $d^{T}$ and $b^{T}$ the teacher’s distances and uncertainties. The first two terms are those of F3Loc; the third is our addition.

It is not certain that a teacher is beneficial, since Gibson already provides the true distances. This will therefore be tested by training with and without a teacher, and also with corrected F3Loc as the teacher.

### E. Order of the Steps and Their Basis in the Literature

The first two steps need no training.

1.  **A better filter for short walks.** PadLoc \[24\] replaces the matching and the filter, but keeps the network. With F3Loc’s released network, its authors report 49.6% instead of 29.1% on 15-photo walks. Their F3Loc results correspond to the released test setting, so the gain with corrected F3Loc is not known. The code is public. We will first reproduce their result and then apply it to corrected F3Loc in fp32 and int8, at all walk lengths.

2.  **F3Loc with 4-bit weights.** The file size, the estimated memory and the accuracy are determined in the same way as for int8. The final part remains in full precision. This applies to the GAP9 only.

3.  **Verification of the training.** F3Loc is retrained unchanged. The result should be close to 47.8% from one photo.

4.  **Photo size.** The three steps of Section XIII-C are carried out, first with F3Loc and then with the small network. The first of them needs no training.

5.  **Smaller networks with a teacher.** ZipDepth \[36\] trained a small depth network in this way. A study on radio signals \[41\] reported little gain, which is a further reason to train both with and without a teacher.

6.  **int8, during training if needed.** If int8 reduces accuracy, int8 rounding can be simulated during training \[37\], as in MiND-SLAM \[33\] for the GAP9.

7.  **A smaller floorplan table and probability map.** Müller et al. \[28\] already store their map with fewer bits on the GAP9. PadLoc \[24\] needs no probability map, because its filter keeps at most ten candidate positions.

8.  **Board measurements.** Memory is measured first, followed by speed. F3Loc in int8 and fp16 can already be measured on the two small computers, independently of the training.

9.  **An anytime version.** An approximate position is provided quickly and refined while time remains. Coarse-to-fine approaches are known in floorplan localization \[20\], but we found no version with a time limit.

10. **UnLoc with the small encoder,** as described in Section XI.

### F. Evaluation in a Real Building

The final system is to be tested in a real building, the ESB building of the American University of Sharjah. The nine Gibson test homes were not used for training either, so our results already hold for homes that are new to the network. These homes are simulated, however, and the step to real photos of a large building is considerable. Table XII shows what the authors of UnLoc report for two real university buildings \[3\].

**Table XII.** Success rate in two real buildings, as published by the authors of UnLoc (%)

| Photos in the walk           | Building used for training (HGE) 100 |  50  |  15  | Building not used for training (CAB) 100 | 50  |  15  |
|:-----------------------------|:------------------------------------:|:----:|:----:|:----------------------------------------:|:---:|:----:|
| F3Loc (single-photo network) |                 36.4                 | 16.7 | 1.2  |                    0                     |  0  |  0   |
| UnLoc                        |                 100                  | 75.0 | 50.6 |                    50                    | 40  | 16.7 |

Both methods were trained on 3,820 photos of HGE and tested on other recordings. CAB has only 2, 5 and 18 walks of 100, 50 and 15 photos. UnLoc includes its final step on HGE. Both methods use the filter; “single-photo” means that the network processes one photo at a time.

Two conclusions follow. First, a network trained on one building should not be expected to work in another without adaptation. Second, a small amount of adaptation can be sufficient. After further training (fine-tuning) on about 200 photos of the second building, UnLoc improved from 40 to 100% on 50-photo walks and from 57 to between 71 and 86% on 35-photo walks (within 2 m; 5 and 7 walks) \[3\]. F3Loc, trained further on the same photos, remained unreliable: on 50-photo walks it reached at most 20%, i.e. one of five walks. This is a further argument for UnLoc as the teacher. These tests are very small, and F3Loc was trained on a single real building, so they indicate a direction rather than the result to expect in ESB.

The plan for ESB is as follows:

1.  **Floorplan.** The floorplan of the selected floor is obtained, reduced to its walls, and brought to a known scale, so that the table of wall distances can be computed.

2.  **Recording.** Walks are recorded with a camera at known positions. Separate walks are reserved for training and for testing.

3.  **Test without adaptation.** F3Loc and UnLoc are tested as they are, to measure the actual gap.

4.  **Fine-tuning.** The networks are trained further on ESB photos. The 200 photos above are a reference point, not a limit: the number is increased step by step until the accuracy no longer improves. The true wall distances follow from the floorplan and the known positions, so they need not be measured by hand.

5.  **Test after adaptation.** The reserved walks are used, preferably on a floor that was not used for fine-tuning. The compressed networks are tested on the same walks.

Complete retraining is therefore not planned for each new building, but fine-tuning is expected to be necessary. The size of the building also matters for speed and memory, because the floorplan table grows with the floor area: on a desktop graphics card, matching one photo took UnLoc 0.88 s in HGE, compared with 0.004 s in Gibson \[3\]. A smaller table is therefore even more important for ESB.

## XIV. Limitations

- **No measurements on real boards are available yet.** Memory and speed on the boards are estimates.

- **All our tests use simulated homes.** Published results show that accuracy can fall sharply in a real building that was not used for training. Section XIII-F describes how this will be addressed.

- **The filter receives the true movement** between photos, as in both papers. With the wheel or motion sensors of a real robot, the success rate may be lower.

- **Only 37 long walks are available.** One walk corresponds to 2.7 points, so small differences there are not conclusive.

- **The small network does not exist yet.** Its accuracy is the main open question, and its photo size has not been decided.

- **Smaller photos were tested with F3Loc only,** and without retraining.

- **UnLoc has been tested less extensively than F3Loc.** Its corrected fp16 version has not been tested yet. Its scripts also use training mode (Section VI), and evaluation mode has not been tested yet.

## XV. Conclusion

Camera-only floorplan localization with F3Loc can be compressed by a factor of four without a measurable loss in accuracy, once a test setting is corrected and the sensitive final part of the network is kept in full precision. The accuracy depends on the number of photos the robot can take. On small computers, the method is currently limited by speed. On microcontrollers, it is limited by memory, which F3Loc still exceeds by a factor of about 25 (GAP9) and 48 (ESP32-P4). The next step is a much smaller network, measured on real boards. It will be trained with UnLoc as its teacher, and also without a teacher for comparison.

## Appendix: Questions from the Project Meetings

Table XIII answers the questions raised in the project meetings and lists the decisions that are still open.

**Table XIII.** Questions from the meetings, with our answers

| Question                                                                         | Answer                                                                                                                                                                                 | Status       |
|:---------------------------------------------------------------------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:-------------|
| Do the current models already fit the small computers? Memory first, then speed. | Memory: F3Loc fits on both. UnLoc fits on the Raspberry Pi 5, and the margin is small on the Jetson Nano. Speed: both exceed 100 ms, so further compression is worthwhile (Section X). | estimate     |
| Start compression with quantization.                                             | F3Loc: 104 to 27 MB, no measurable loss (Section VII). UnLoc: 1.2 GB to 315 MB, 0 to 3 points lost on longer walks and 4 on 15-photo walks (Section IX).                               | F3Loc done   |
| What other ways of compression are there?                                        | Smaller photos and a smaller network. Both require training (Section XIII).                                                                                                            | planned      |
| What are the photos matched against?                                             | The 2D floorplan, an image with 1 cm per pixel. It is converted once into a table of wall distances for every 10 cm and 10° (Section III-B).                                    | done         |
| Do these methods use a laser?                                                    | No, only a camera. The network makes the camera act like a virtual laser scanner. LASER \[12\] is the name of a camera method, not a sensor.                                           | done         |
| What is the output, and how is it stored?                                        | For each photo: $x$ and $y$ in metres and a heading. The filter also keeps a probability for every position and heading, as large as the floorplan table (Section III-D).              | done         |
| How novel is this work?                                                          | No published method that predicts wall distances from a camera and matches them with a floorplan was found on small boards (Section II, Table I).                                      | repeat later |

**Decisions still open**

1\) Should the system answer within 33 ms or 100 ms per photo, and are the targets in Table IX right?

2\) Which next step should be taken first, e.g. F3Loc with UnLoc as the teacher (Section XI)?

3\) Should corrected F3Loc be the reference, and can training begin?

## Code and Results

Code, notebooks and full results are in the folder `warda` at <https://github.com/wardacoderAUS/Floorplan-Based-Visual-Localization-on-Resource-Constrained-Robots>.

## References

\[1\] C. Laoudias, A. Moreira, S. Kim, S. Lee, L. Wirola, and C. Fischione, “A survey of enabling technologies for network localization, tracking, and navigation,” *IEEE Commun. Surveys Tuts.*, vol. 20, no. 4, pp. 3607–3644, 2018.

\[2\] C. Chen, R. Wang, C. Vogel, and M. Pollefeys, “F3Loc: Fusion and filtering for floorplan localization,” in *Proc. IEEE/CVF CVPR*, 2024.

\[3\] M. Wüest, F. Engelmann, O. Miksik, M. Pollefeys, and D. Barath, “UnLoc: Leveraging depth uncertainties for floorplan localization,” in *Proc. ICLR*, 2026.

\[4\] NVIDIA, “JetBot AI robot kit.” \[Online\]. Available: <https://www.nvidia.com/en-gb/autonomous-machines/embedded-systems/jetbot-ai-robot-kit>

\[5\] “TurtleBot 4 user manual: Features.” \[Online\]. Available: <https://turtlebot.github.io/turtlebot4-user-manual/overview/features.html>

\[6\] H. Müller, V. Kartsch, and L. Benini, “GAP9Shield: A 150GOPS AI-capable ultra-low power module for vision and ranging applications on nano-drones,” arXiv:2407.13706, 2024.

\[7\] Y. Ke, “Intelligent robotic arm design based on ESP32-P4 for industrial applications,” Espressif Developer Portal, Jan. 2026. \[Online\]. Available: <https://developer.espressif.com/blog/2026/01/esp32p4-robotic-arm-design/>

\[8\] F. Dellaert, D. Fox, W. Burgard, and S. Thrun, “Monte Carlo localization for mobile robots,” in *Proc. IEEE ICRA*, 1999.

\[9\] F. Boniardi, A. Valada, R. Mohan, T. Caselitz, and W. Burgard, “Robot localization in floor plans using a room layout edge extraction network,” in *Proc. IEEE/RSJ IROS*, 2019.

\[10\] P. Karkus, D. Hsu, and W. S. Lee, “Particle filter networks with application to visual localization,” in *Proc. CoRL*, 2018.

\[11\] H. Howard-Jenkins, J.-R. Ruiz-Sarmiento, and V. A. Prisacariu, “LaLaLoc: Latent layout localisation in dynamic, unvisited environments,” in *Proc. IEEE/CVF ICCV*, 2021.

\[12\] Z. Min *et al.*, “LASER: Latent space rendering for 2D visual localization,” in *Proc. IEEE/CVF CVPR*, 2022.

\[13\] L. Yang *et al.*, “Depth Anything V2,” in *Proc. NeurIPS*, 2024.

\[14\] Y. Grader and H. Averbuch-Elor, “Supercharging floorplan localization with semantic rays,” in *Proc. IEEE/CVF ICCV*, 2025.

\[15\] K. Ye, M. Chen, X. Zhang, and X. Yang, “Fusion of depth and semantics for probabilistic floorplan localization,” in *Proc. IEEE/CVF CVPR*, 2026.

\[16\] B. Chen, J. Kang, H. Yang, P. Zhong, and J. Wang, “Perspective from a higher dimension: Can 3D geometric priors help visual floorplan localization?” in *Proc. ACM Multimedia*, 2025.

\[17\] B. Chen, S. Yan, Y. Cui, J. Kang, P. Zhong, and J. Wang, “Perspective from a broader context: Can room style knowledge help visual floorplan localization?” in *Proc. AAAI*, 2026.

\[18\] P. Zhong *et al.*, “DisCo-FLoc: Semantic-free floorplan localization via SE(2)-aware contrastive disambiguation,” arXiv:2601.01822, 2026.

\[19\] H. Peng *et al.*, “FreeLoc: Online floorplan localization via diffusion-aided pose refinement,” arXiv:2610.05011, 2026.

\[20\] S. Meng *et al.*, “From uncertainty to determinism: Coarse-to-fine visual floorplan localization without ray matching,” arXiv:2607.26817, 2026.

\[21\] J. Han *et al.*, “GALoc: Gravity aligned wireframes for depth-free monocular floorplan localization,” arXiv:2609.08385, 2026.

\[22\] A. Umemura, T. Kuwahara, M. Pollefeys, and D. Barath, “Z-FLoc: Zero-shot floorplan localization via geometric primitives,” arXiv:2606.04788, 2026.

\[23\] J. Cho, R. Cai, and H. Averbuch-Elor, “SceneAligner: 3D-grounded floorplan localization in the wild,” in *Proc. NeurIPS*, 2026.

\[24\] M. Bookhahn and F. Neumann, “PadLoc: Training-free floor-plan localization by sparse geometric matching,” arXiv:2611.05172, 2026.

\[25\] C. Lopes, R. Maffei, and M. Kolberg, “Monocular depth estimation applied to global localization over 2D floor plans using free space density,” *J. Intell. Robot. Syst.*, vol. 111, no. 1, 2024.

\[26\] N. Zimmerman, M. Sodano, E. Marks, J. Behley, and C. Stachniss, “Constructing metric-semantic maps using floor plan priors for long-term indoor localization,” in *Proc. IEEE/RSJ IROS*, 2023.

\[27\] W. Winterhalter, F. Fleckenstein, B. Steder, L. Spinello, and W. Burgard, “Accurate indoor localization for RGB-D smartphones and tablets given 2D floor plans,” in *Proc. IEEE/RSJ IROS*, 2015, pp. 3138–3143.

\[28\] H. Müller *et al.*, “Fully on-board low-power localization with multizone time-of-flight sensors on nano-UAVs,” arXiv:2212.00710, 2022.

\[29\] N. Zimmerman, H. Müller, M. Magno, and L. Benini, “Fully onboard low-power localization with semantic sensor fusion on a nano-UAV using floor plans,” in *Proc. IEEE ICRA*, 2024.

\[30\] V. Niculescu, T. Polonelli, M. Magno, and L. Benini, “NanoSLAM: Enabling fully onboard SLAM for tiny robots,” *IEEE Internet Things J.*, vol. 11, no. 8, pp. 13584–13607, 2024.

\[31\] J. Kühne, C. Vogt, M. Magno, and L. Benini, “LEVIO: Lightweight embedded visual inertial odometry for resource-constrained devices,” arXiv:2602.03294, 2026.

\[32\] A. Marchei, L. Lamberti, D. Palossi, and L. Benini, “TinyDEVO: Deep event-based visual odometry on ultra-low-power multi-core microcontrollers,” arXiv:2604.08060, 2026.

\[33\] L. Crupi, L. Lamberti, A. Giusti, and D. Palossi, “MiND-SLAM: A microcontroller-deployable neural dense SLAM,” arXiv:2612.30703, 2026.

\[34\] V. Peluso *et al.*, “Monocular depth perception on microcontrollers for edge applications,” *IEEE Trans. Circuits Syst. Video Technol.*, 2022.

\[35\] D. Nadalini *et al.*, “Multi-modal on-device learning for monocular depth estimation on ultra-low-power MCUs,” arXiv:2512.00086, 2025.

\[36\] F. Tosi, L. Bartolomei, M. Poggi, and S. Mattoccia, “ZipDepth: Bringing lightweight zero-shot monocular depth anywhere, on any device,” arXiv:2607.08771, 2026.

\[37\] B. Jacob *et al.*, “Quantization and training of neural networks for efficient integer-arithmetic-only inference,” in *Proc. IEEE/CVF CVPR*, 2018.

\[38\] X. Shen *et al.*, “QuartDepth: Post-training quantization for real-time depth estimation on the edge,” arXiv:2503.16709, 2025.

\[39\] E. Lomurno, G. Corti, G. Bossi, M. Pariente, and M. Matteucci, “DIAPASON: Quantization-aware self-distillation for classification and dense prediction on the GAP9 microcontroller,” arXiv:2611.39696, 2026.

\[40\] G. Hinton, O. Vinyals, and J. Dean, “Distilling the knowledge in a neural network,” arXiv:1503.02531, 2015.

\[41\] T. Suwannaphong, F. Jovan, I. Craddock, and R. McConville, “Optimising TinyML with quantization and distillation of transformer and mamba models for indoor localisation on edge devices,” *Sci. Rep.*, vol. 15, art. 10081, 2025.

\[42\] K. He, X. Zhang, S. Ren, and J. Sun, “Deep residual learning for image recognition,” in *Proc. IEEE CVPR*, 2016.

\[43\] S. Ioffe and C. Szegedy, “Batch normalization: Accelerating deep network training by reducing internal covariate shift,” in *Proc. ICML*, 2015.

\[44\] Lightning AI, “LightningModule,” PyTorch Lightning documentation. \[Online\]. Available: <https://lightning.ai/docs/pytorch/stable/common/lightning_module.html>

\[45\] Espressif Systems, “ESP-DL user guide.” \[Online\]. Available: <https://docs.espressif.com/projects/esp-dl/en/latest/>

\[46\] A. Howard *et al.*, “Searching for MobileNetV3,” in *Proc. IEEE/CVF ICCV*, 2019.
