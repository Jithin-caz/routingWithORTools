import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import networkx as nx
from ortools.constraint_solver import routing_enums_pb2, pywrapcp
import io
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def create_data_model(num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends):
    """Creates the data model for the routing problem."""
    data = {}
    data['demands'] = demands
    data['num_vehicles'] = num_vehicles
    data['vehicle_capacities'] = vehicle_capacities
    data['num_nodes'] = num_nodes
    data['starts'] = starts
    data['ends'] = ends
    logging.info(f"OR-Tools data model created: {data}")
    return data

def get_all_routes(solution, routing, manager, num_vehicles):
    """Gets all routes from the solution and returns them as a list of lists."""
    all_routes = []
    for vehicle_id in range(num_vehicles):
        route = []
        index = routing.Start(vehicle_id)
        while not routing.IsEnd(index):
            node_index = manager.IndexToNode(index)
            route.append(node_index)
            index = solution.Value(routing.NextVar(index))
        route.append(manager.IndexToNode(index))
        # Add only routes that are actually used
        if len(route) > 2 or (len(route) == 2 and route[0] != route[1]):
             all_routes.append(route)
    logging.info(f"Extracted routes from solution: {all_routes}")
    return all_routes

def plot_solution(graph_weights, all_routes, title, num_vehicles, starts):
    """Creates a plot and returns it as an in-memory image buffer."""
    logging.info("Generating OR-Tools solution plot.")
    G = nx.Graph()
    for i in range(len(graph_weights)):
        for j in range(i, len(graph_weights)):
             if graph_weights[i][j] is not None and graph_weights[i][j] > 0:
                G.add_edge(i, j, weight=graph_weights[i][j])

    if not G.nodes:
        logging.warning("Graph has no nodes to plot.")
        return None

    pos = nx.spring_layout(G, seed=42)
    plt.figure(figsize=(12, 8))
    nx.draw_networkx_nodes(G, pos, node_color='skyblue', node_size=700)
    nx.draw_networkx_labels(G, pos, font_size=10, font_weight='bold')
    nx.draw_networkx_edges(G, pos, alpha=0.3, edge_color='gray')
    edge_labels = nx.get_edge_attributes(G, 'weight')
    nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_size=8)
    nx.draw_networkx_nodes(G, pos, nodelist=starts, node_color='red', node_size=800)
    
    colors = ['green', 'blue', 'purple', 'orange', 'brown', 'cyan']
    for i, route in enumerate(all_routes):
        route_edges = list(zip(route, route[1:]))
        color = colors[i % len(colors)]
        nx.draw_networkx_edges(
            G, pos, edgelist=route_edges, edge_color=color, width=2.5,
            arrows=True, arrowstyle='->', arrowsize=20
        )
    plt.title(title, fontsize=16)
    plt.axis('off')
    
    buf = io.BytesIO()
    plt.savefig(buf, format='png', bbox_inches='tight')
    plt.close()
    buf.seek(0)
    logging.info("Solution plot generated successfully.")
    return buf.getvalue()

def format_solution_text(data, manager, routing, solution):
    """Formats the VRP solution into a readable string."""
    if not solution: return "No solution found!"
    output_text = f"**Objective (Total Distance):** {solution.ObjectiveValue()} km\n\n"
    total_load = 0
    for vehicle_id in range(data['num_vehicles']):
        index = routing.Start(vehicle_id)
        # Check if the vehicle is used
        if routing.IsEnd(solution.Value(routing.NextVar(index))):
            continue
            
        output_text += f"**Route for Vehicle {vehicle_id} (Capacity: {data['vehicle_capacities'][vehicle_id]})**\n"
        route_load = 0
        route_nodes = []
        while not routing.IsEnd(index):
            node_index = manager.IndexToNode(index)
            route_nodes.append(str(node_index))
            load = data['demands'][node_index]
            route_load += load
            index = solution.Value(routing.NextVar(index))
        node_index = manager.IndexToNode(index)
        route_nodes.append(str(node_index))
        output_text += f"* Path: {' -> '.join(route_nodes)}\n"
        output_text += f"* Load of the route: {route_load} kg\n\n"
        total_load += route_load
    output_text += f"**Total load of all routes:** {total_load} kg"
    return output_text

def run_or_tools_solver(num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends, distance_matrix):
    """Main orchestrator function for the OR-Tools VRP solver."""
    logging.info("Starting OR-Tools VRP solver.")
    data = create_data_model(num_nodes, demands, num_vehicles, vehicle_capacities, starts, ends)
    manager = pywrapcp.RoutingIndexManager(data['num_nodes'], data['num_vehicles'], data['starts'], data['ends'])
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index, to_index):
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        dist = distance_matrix[from_node][to_node]
        return 0 if dist is None else int(dist) # OR-Tools requires integers

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    def demand_callback(from_index):
        from_node = manager.IndexToNode(from_index)
        return data['demands'][from_node]

    demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_callback_index, 0, data['vehicle_capacities'], True, 'Capacity'
    )

    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC)
    search_parameters.local_search_metaheuristic = (routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH)
    search_parameters.time_limit.FromSeconds(5)

    solution = routing.SolveWithParameters(search_parameters)
    
    if solution:
        logging.info("OR-Tools solver found a solution.")
        solution_text = format_solution_text(data, manager, routing, solution)
        all_routes = get_all_routes(solution, routing, manager, num_vehicles)
        plot_image_buffer = plot_solution(distance_matrix, all_routes, "OR-Tools VRP Solution", num_vehicles, starts)
        return solution_text, plot_image_buffer, all_routes
    else:
        logging.warning("OR-Tools solver did not find a solution.")
        return "No solution found by OR-Tools!", None, None