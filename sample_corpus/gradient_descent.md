# Gradient descent

## Idea
Gradient descent is an iterative method for minimising a differentiable function. At each step it moves the parameters a small amount in the direction opposite to the gradient, because the gradient points in the direction of steepest increase. The size of each step is controlled by a number called the learning rate.

## Learning rate
If the learning rate is too large, the updates can overshoot the minimum and the loss may diverge. If it is too small, training converges very slowly. Schedules that lower the learning rate over time, and adaptive methods such as Adam, are common ways to handle this trade-off.

## Variants
Batch gradient descent computes the gradient on the whole dataset at every step. Stochastic gradient descent uses a single example per step, which makes each update cheap but noisy. Mini-batch gradient descent uses a small batch, often 32 to 512 examples, and is the standard choice for training neural networks.
