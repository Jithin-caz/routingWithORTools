import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend to avoid GUI errors
import matplotlib.pyplot as plt
import networkx as nx
from ortools.constraint_solver import routing_enums_pb2, pywrapcp

def create_data_model(num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends):
    """Stores the data for the problem."""
    data = {}
    data['demands'] = demands
    data['num_vehicles'] = num_vehicles
    data['vehicle_capacities'] = vehicle_capacities
    data['num_nodes'] = num_nodes
    data['starts'] = starts
    data['ends'] = ends
    return data

def get_all_routes(solution, routing, manager, num_vehicles):
    """Extracts all solution routes as a list of lists."""
    all_routes = []
    for vehicle_id in range(num_vehicles):
        route = []
        index = routing.Start(vehicle_id)
        while not routing.IsEnd(index):
            node_index = manager.IndexToNode(index)
            route.append(node_index)
            index = solution.Value(routing.NextVar(index))
        route.append(manager.IndexToNode(index)) # Add the end node
        all_routes.append(route)
    return all_routes

def plot_solution(graph_weights, all_routes, title, num_vehicles, starts, blocked_routes=None):
    """Creates and saves a plot of the graph and the solution routes."""
    G = nx.Graph()
    
    # Add nodes and edges from the defined graph
    for from_node, connections in graph_weights.items():
        for to_node, weight in connections.items():
            G.add_edge(from_node, to_node, weight=weight)

    pos = nx.spring_layout(G, seed=42)
    plt.figure(figsize=(14, 10))

    # Draw the base graph
    nx.draw_networkx_nodes(G, pos, node_color='skyblue', node_size=700)
    nx.draw_networkx_labels(G, pos, font_size=10, font_weight='bold')
    nx.draw_networkx_edges(G, pos, alpha=0.3, edge_color='gray')
    edge_labels = nx.get_edge_attributes(G, 'weight')
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_size=8)
    
    # Highlight depot/start nodes
    nx.draw_networkx_nodes(G, pos, nodelist=starts, node_color='red', node_size=800)

    # Define a color palette for vehicle routes
    colors = ['green', 'blue', 'purple', 'orange', 'brown', 'cyan']
    
    # Highlight the calculated routes for each vehicle
    for i, route in enumerate(all_routes):
        # Only draw routes that have more than 2 nodes (i.e., actually go somewhere)
        if len(route) > 2 or (len(route) == 2 and route[0] != route[1]):
            route_edges = list(zip(route, route[1:]))
            color = colors[i % len(colors)]
            nx.draw_networkx_edges(
                G, pos, edgelist=route_edges, edge_color=color, width=2.5, 
                arrows=True, arrowstyle='->', arrowsize=20, 
                label=f'Vehicle {i}'
            )
            
    # Highlight blocked paths if any
    if blocked_routes:
        blocked_edges = [(u, v) for u, v in blocked_routes if G.has_edge(u, v)]
        nx.draw_networkx_edges(G, pos, edgelist=blocked_edges, edge_color='red', width=2.0, style='dashed')

    plt.title(title, fontsize=16)
    plt.axis('off')
    
    # Save the figure
    filename = title.replace(' ', '_').lower() + '.png'
    plt.savefig(filename, bbox_inches='tight')
    plt.close()
    print(f"✅ Plot saved as {filename}")

def print_solution(data, manager, routing, solution):
    """Prints solution on console for multiple vehicles."""
    if not solution: return
    print(f'Objective (total weight): {solution.ObjectiveValue()}')
    total_load = 0
    for vehicle_id in range(data['num_vehicles']):
        index = routing.Start(vehicle_id)
        route_str = f'Route for Vehicle {vehicle_id} (Capacity: {data["vehicle_capacities"][vehicle_id]}):\n'
        route_load = 0
        
        # Check if the vehicle is used
        if routing.IsEnd(solution.Value(routing.NextVar(index))):
            route_str += '  Not used.\n'
        else:
            while not routing.IsEnd(index):
                node_index = manager.IndexToNode(index)
                load = data['demands'][node_index]
                route_load += load
                route_str += f' Node {node_index} (Load: {load}) ->'
                index = solution.Value(routing.NextVar(index))
            
            node_index = manager.IndexToNode(index) # End node
            route_str += f' Node {node_index} (Load: {data["demands"][node_index]})\n'
            route_str += f'  Load of the route: {route_load}\n'
            total_load += route_load
            
        print(route_str)
    print(f'Total load of all routes: {total_load}')

def solve_vrp(data, graph_weights, blocked_routes=None):
    """Solves the Capacitated VRP for a multi-vehicle, multi-depot scenario."""
    manager = pywrapcp.RoutingIndexManager(
        data['num_nodes'], 
        data['num_vehicles'], 
        data['starts'], 
        data['ends']
    )
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index, to_index):
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        
        # Handle blocked routes with a very high cost
        if blocked_routes and ((from_node, to_node) in blocked_routes or (to_node, from_node) in blocked_routes):
            return 999999
        
        weight = graph_weights.get(from_node, {}).get(to_node)
        # Return high cost for non-existent paths
        return weight if weight is not None else 999999

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    def demand_callback(from_index):
        from_node = manager.IndexToNode(from_index)
        return data['demands'][from_node]

    demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_callback_index, 
        0,  # null capacity slack
        data['vehicle_capacities'],  # list of capacities for each vehicle
        True,  # start cumul to zero
        'Capacity'
    )

    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC)
    search_parameters.local_search_metaheuristic = (routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH)
    search_parameters.time_limit.FromSeconds(5) # Increased time limit for more complex problems

    solution = routing.SolveWithParameters(search_parameters)
    
    if solution:
        print_solution(data, manager, routing, solution)
        return solution, routing, manager
    else:
        print("No solution found!")
        return None, None, None

def main():
    """Entry point of the program with a multi-vehicle scenario."""
    num_nodes = 7 # Increased nodes for a more complex example
    graph_weights = {
        0: {1: 10, 2: 30, 6: 15},
        1: {0: 10, 2: 5, 3: 20},
        2: {0: 30, 1: 5, 4: 15},
        3: {1: 20, 4: 8, 5: 25},
        4: {2: 15, 3: 8, 5: 12},
        5: {3: 25, 4: 12, 6: 18},
        6: {0: 15, 5: 18}
    }
    # Demands: Node 0 and 6 are depots/hubs with no demand
    demands = [0, 5, 8, 4, 10, 6, 0]
    
    # --- SCENARIO SETUP ---
    num_vehicles = 2
    # Vehicle 0 is smaller, Vehicle 1 is larger
    vehicle_capacities = [20, 25] 
    # Both vehicles start at the main depot (Node 0)
    starts = [0, 6]
    # Vehicle 0 must end at Node 6, Vehicle 1 must return to Node 0
    ends = [6, 0]
    
    data = create_data_model(num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends)
    
    print("--- 🚚 CALCULATING INITIAL OPTIMAL ROUTES ---")
    initial_solution, routing, manager = solve_vrp(data, graph_weights)
    if initial_solution:
        initial_routes = get_all_routes(initial_solution, routing, manager, num_vehicles)
        plot_solution(graph_weights, initial_routes, "Initial Optimal Routes", num_vehicles, starts)
    print("-" * 45)
    
    print("\n\n--- 🚧 BLOCKAGE DETECTED on path 2 -> 4! RE-ROUTING... ---")
    blocked_routes = [(0, 2)]
    
    new_solution, routing, manager = solve_vrp(data, graph_weights, blocked_routes=blocked_routes)
    if new_solution:
        new_routes = get_all_routes(new_solution, routing, manager, num_vehicles)
        plot_solution(graph_weights, new_routes, "New Routes After Blockage", num_vehicles, starts, blocked_routes)
    print("-" * 45)

if __name__ == '__main__':
    main()