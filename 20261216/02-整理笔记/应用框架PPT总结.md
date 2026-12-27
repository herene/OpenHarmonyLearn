# 《应用框架与应用开发》PPT 总结

> 主讲：吴明瑜（IPADS@SJTU），149 页；完整学习版见 [[Day3-应用框架与应用开发]]。

> 来源：应用框架.pptx（共 149 页），上海交通大学并行与分布式系统研究所（IPADS@SJTU）
> 主题：OpenHarmony 应用框架

## 1. 应用框架的动机与概念（第 1–15 页）

- 从 GUI、用户交互、持久化存储三大动机出发，说明为什么需要应用框架（第 3 页）
- 应用框架是可复用的"半成品"应用，具备模块化、可复用性、可扩展性和控制反转四大特征（第 9 页）
- 介绍最小 OpenHarmony 应用模型：Ability、AbilityStage、UIAbility、ExtensionAbility（第 14 页）

## 2. GUI 应用设计：声明式 UI 与状态管理（第 16–101 页）

- 对比 Android 命令式 UI 与声明式 UI（UI ≈ build(state)），引入 ArkUI 框架和 Jetpack Compose（第 26 页）
- 通过贯穿全篇的"设备巡检 App"案例讲解 ArkTS 组件、条件/循环渲染、@State 状态管理（第 30 页）
- 梳理 MVC → MVP → MVVM 演进，落到 View / ViewModel / Repository 三层架构（第 45 页）
- 讲解事件处理分类（用户事件、UI 局部事件、生命周期事件、外部更新），以及单向数据流、状态所有权和"为同一事实维护两份状态"的反面案例（第 86 页）
- 组件协作：@Prop 父子传参、LocalStorage 共享状态、状态管理 V2（第 96 页）

## 3. 执行抽象（第 102–139 页）

- UIAbility 是系统可管理的执行组件，讲解 onCreate / onForeground 等生命周期（第 107 页）
- Want 机制：显式 Want（指定组件）与隐式 Want（描述意图、系统匹配），以及 Want 的数据与安全边界（第 116 页）
- Mission / MissionList 任务管理，launchType 三种实例策略：singleton、multiton、specified（第 130 页）
- 后台任务（短时任务 requestSuspendDelay、连续任务）与服务卡片 FormExtensionAbility（第 136 页）

## 4. 应用模型、包与进程（第 140–149 页）

- Module / HAP / App Pack 的构建与部署边界（第 141 页）
- Stage 模型分层：Application → HAP(AbilityStage) → UIAbility → WindowStage → Page（第 143 页）
- 进程与主线程：生命周期和渲染在主线程，重计算交给 Worker（第 148 页）

## 核心主线

整份 PPT 以一个不断演进的"设备巡检 App"为案例，从画界面（声明式 UI）→ 管状态（分层架构）→ 处理事件 → 系统执行调度（Want / Mission / Stage 模型）层层递进，最终落脚在：应用框架不仅帮助"画界面"，还负责把用户意图转换为系统可定位、调度和恢复的执行单元（第 149 页）。


## 思考方向
- 做大作业的时候，考虑用一个index做完所有的东西：状态、渲染与操作，对比VM这些模型架构，看哪个速度更快，效率更好。即根据任务可以裁剪或者添加。