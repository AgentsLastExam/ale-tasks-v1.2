"""Original QUITS repeat layout, independent of the submitted sampler layout."""

import networkx as nx
from quits import CircuitBuildOptions, ErrorModel
from quits.qldpc_code import QlpPolyCode
from quits.qldpc_code.circuit_construction.cardinal import CardinalBuilder


POLYNOMIALS = {
    24: ([[[0, 2], [1, 2]], [[0, 1], [1, 2]]], [[[0, 2], [1, 2]], [[0, 1], [0, 1]]], 3),
    40: ([[[1, 3], [1, 4]], [[1, 4], [1, 4]]], [[[0, 1], [3, 4]], [[0, 4], [0, 4]]], 5),
    56: ([[[1, 5], [1, 3]], [[0, 2], [0, 3]]], [[[2, 5], [0, 1]], [[5, 6], [4, 6]]], 7),
}


def schedule(builder):
    code = builder.code
    for direction in "ENSW":
        edges = getattr(code, "edges_" + direction)
        graph = nx.empty_graph(len(edges))
        graph.add_edges_from((left, right) for left in range(len(edges))
                             for right in range(left + 1, len(edges))
                             if set(edges[left]) & set(edges[right]))
        colors = nx.coloring.greedy_color(graph, strategy="DSATUR")
        layers = {color: [] for color in sorted(set(colors.values()))}
        for index, edge in enumerate(edges):
            layers[colors[index]].append(edge)
        setattr(code, "colored_edges_" + direction, layers)
        code.num_colors[direction] = len(layers)
    code.depth = sum(code.num_colors.values())


def decoder_circuit(parameters, noise):
    CardinalBuilder.color_edges = schedule
    return QlpPolyCode(*POLYNOMIALS[parameters["n"]]).build_circuit(
        strategy="cardinal", error_model=ErrorModel(noise, noise, noise, noise),
        num_rounds=parameters["num_rounds"], basis="Z", seed=1,
        circuit_build_options=CircuitBuildOptions(),
    )
