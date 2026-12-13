# Attention in transformers

## Self-attention
Self-attention lets every token in a sequence look at every other token and decide how much each one matters. Each token is projected into a query, a key and a value vector. The attention weight between two tokens is the softmax of the dot product of one token's query with the other token's key, divided by the square root of the key dimension.

## Multi-head attention
Multi-head attention runs several attention operations in parallel with different learned projections, so the model can attend to different kinds of relationships at once. The transformer architecture was introduced in the 2017 paper Attention Is All You Need.
