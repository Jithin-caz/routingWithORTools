import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend to avoid GUI errors
import matplotlib.pyplot as plt
import networkx as nx
from ortools.constraint_solver import routing_enums_pb2, pywrapcp

def create_data_model(num_nodes, demands, vehicle_capacity):
    """Stores the data for the problem."""
    data = {}
    data['demands'] = demands
    data['vehicle_capacities'] = [vehicle_capacity]
    data['num_vehicles'] = 1
    data['num_nodes'] = num_nodes
    data['depot'] = 0
    return data

def get_route(solution, routing, manager):
    """Extracts the solution route as a list of node indices."""
    route = []
    index = routing.Start(0)
    while not routing.IsEnd(index):
        node_index = manager.IndexToNode(index)
        route.append(node_index)
        index = solution.Value(routing.NextVar(index))
    route.append(manager.IndexToNode(index)) # Add depot at the end
    return route

def plot_solution(graph_weights, route, title, blocked_routes=None):
    """Creates and saves a plot of the graph and the solution route."""
    G = nx.Graph()
    
    # Add nodes and edges from the defined graph
    for from_node, connections in graph_weights.items():
        for to_node, weight in connections.items():
            G.add_edge(from_node, to_node, weight=weight)

    # Automatically determine node positions for a clean layout
    pos = nx.spring_layout(G, seed=42)
    
    plt.figure(figsize=(12, 8))

    # Draw the base graph (all possible paths)
    nx.draw_networkx_nodes(G, pos, node_color='skyblue', node_size=700)
    nx.draw_networkx_labels(G, pos, font_size=10, font_weight='bold')
    nx.draw_networkx_edges(G, pos, alpha=0.3, edge_color='gray')
    edge_labels = nx.get_edge_attributes(G, 'weight')
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_size=8)
    
    # Highlight the depot node
    nx.draw_networkx_nodes(G, pos, nodelist=[0], node_color='red', node_size=800)

    # Highlight the calculated route
    route_edges = list(zip(route, route[1:]))
    nx.draw_networkx_edges(G, pos, edgelist=route_edges, edge_color='green', width=2.5, arrows=True, arrowstyle='->', arrowsize=20)
    
    # Highlight blocked paths if any
    if blocked_routes:
        blocked_edges = [(u, v) for u, v in blocked_routes if G.has_edge(u, v)]
        nx.draw_networkx_edges(G, pos, edgelist=blocked_edges, edge_color='red', width=2.0, style='dashed')

    plt.title(title, fontsize=16)
    plt.axis('off') # Hide the axes
    
    # Save the figure
    filename = title.replace(' ', '_').lower() + '.png'
    plt.savefig(filename, bbox_inches='tight')
    plt.close() # Close the figure to free memory
    print(f"✅ Plot saved as {filename}")

def print_solution(data, manager, routing, solution):
    """Prints solution on console."""
    if not solution: return
    print(f'Objective (total weight): {solution.ObjectiveValue()}')
    total_load = 0
    route_str = 'Route for vehicle 0:\n'
    index = routing.Start(0)
    while not routing.IsEnd(index):
        node_index = manager.IndexToNode(index)
        load = data['demands'][node_index]
        total_load += load
        route_str += f' Node {node_index} (Load: {load}) ->'
        index = solution.Value(routing.NextVar(index))
    node_index = manager.IndexToNode(index)
    route_str += f' Node {node_index} (Load: {data["demands"][node_index]})\n'
    print(route_str)
    print(f'Total load of the route: {total_load}')

def solve_vrp(data, graph_weights, blocked_routes=None):
    """Solves the Capacitated VRP based on a defined graph."""
    manager = pywrapcp.RoutingIndexManager(data['num_nodes'], data['num_vehicles'], data['depot'])
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index, to_index):
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        
        if blocked_routes and (from_node, to_node) in blocked_routes: return 999999
        weight = graph_weights.get(from_node, {}).get(to_node)
        return weight if weight is not None else 999999

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    def demand_callback(from_index):
        from_node = manager.IndexToNode(from_index)
        return data['demands'][from_node]

    demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(demand_callback_index, 0, data['vehicle_capacities'], True, 'Capacity')

    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC)
    search_parameters.local_search_metaheuristic = (routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH)
    search_parameters.time_limit.FromSeconds(1)

    solution = routing.SolveWithParameters(search_parameters)
    
    if solution:
        print_solution(data, manager, routing, solution)
        return solution, routing, manager
    else:
        print("No solution found!")
        return None, None, None

def main():
    """Entry point of the program."""
    num_nodes = 6
    graph_weights = {
        0: {1: 10, 2: 30},
        1: {0: 10, 2: 5, 3: 20},
        2: {0: 30, 1: 5, 4: 15},
        3: {1: 20, 4: 8, 5: 25},
        4: {2: 15, 3: 8, 5: 12},
        5: {3: 25, 4: 12}
    }
    demands = [0, 5, 8, 4, 10, 6]
    vehicle_capacity = 35
    
    data = create_data_model(num_nodes, demands, vehicle_capacity)
    
    print("--- 🚚 CALCULATING INITIAL OPTIMAL ROUTE ---")
    initial_solution, routing, manager = solve_vrp(data, graph_weights)
    if initial_solution:
        initial_route = get_route(initial_solution, routing, manager)
        plot_solution(graph_weights, initial_route, "Initial Optimal Route")
    print("-" * 45)
    
    print("\n\n--- 🚧 BLOCKAGE DETECTED on path 3 -> 4! RE-ROUTING... ---")
    blocked_routes = [(3, 4), (4, 3)]
    
    new_solution, routing, manager = solve_vrp(data, graph_weights, blocked_routes=blocked_routes)
    if new_solution:
        new_route = get_route(new_solution, routing, manager)
        plot_solution(graph_weights, new_route, "New Route After Blockage", blocked_routes)
    print("-" * 45)

if __name__ == '__main__':
    main()