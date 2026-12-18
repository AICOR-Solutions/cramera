"""
The laboratory plugin of the viewer: the Laboratory side panel and the routes it calls
to install the shipped laboratories, list the devices and operate the contact
simulation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path

from typing_extensions import Any, Callable, Dict, List, Optional, Type, TypeVar

from cramera.confinement import ConfinedDirectory
from cramera.http.messages import HttpMethod, Request, Response
from cramera.locations import DataLocations
from cramera.plugins import (
    PageEntry,
    PluginContext,
    PluginPrefixRoute,
    PluginRoute,
    RouteDeclaration,
    ViewerPlugin,
)

from cramera_laboratory.devices import DeviceShelf
from cramera_laboratory.exceptions import DemoBusy, InvalidRequestBody
from cramera_laboratory.resources import LaboratoryInstallation, LaboratoryShelf
from cramera_laboratory.robot_view import RobotLaboratoryView
from cramera_laboratory.task_runs import TaskProcess
from cramera_laboratory.session import (
    ContactSimulation,
    MujocoSimulations,
    SimulationFactory,
    SimulationSession,
)
from cramera_protocol.document import JsonDocument
from cramera_protocol.laboratory.runs import DemoRoute, LaboratoryDemo, TaskRunState
from cramera_protocol.viewer import NavigationGroup
from cramera_protocol.laboratory.physics import (
    CentrifugeRequest,
    DispenserRequest,
    EmptyRequest,
    InstalledLaboratory,
    InstrumentRequest,
    LaboratoryCatalog,
    LaboratoryChoice,
    LaboratoryEntry,
    LaboratoryFile,
    LaboratoryName,
    LaboratoryRoute,
    LiquidRequest,
    ManualRequest,
    OpeningRequest,
    TargetRequest,
)

WEB_DIRECTORY = Path(__file__).parent / "web"
"""
The plugin's browser files.
"""

EMPTY_OBJECT = "{}"
"""
The body of a request that gives nothing.
"""

DocumentType = TypeVar("DocumentType", bound=JsonDocument)
"""
A request document class.
"""

# %% routes


@dataclass(frozen=True)
class CommandRoute:
    """
    A route that applies one command to the running simulation.
    """

    route: LaboratoryRoute
    """
    The route.
    """

    document_class: Type[JsonDocument]
    """
    The document its requests carry.
    """

    action: Callable[[ContactSimulation, Any], None]
    """
    What the command does with the simulation and the request's document.
    """


COMMAND_ROUTES = (
    CommandRoute(
        LaboratoryRoute.RESET, EmptyRequest, lambda simulation, _: simulation.reset()
    ),
    CommandRoute(
        LaboratoryRoute.RELEASE,
        EmptyRequest,
        lambda simulation, _: simulation.release(),
    ),
    CommandRoute(
        LaboratoryRoute.TARE, EmptyRequest, lambda simulation, _: simulation.tare()
    ),
    CommandRoute(
        LaboratoryRoute.TARGET,
        TargetRequest,
        lambda simulation, request: simulation.set_target(request),
    ),
    CommandRoute(
        LaboratoryRoute.LIQUID,
        LiquidRequest,
        lambda simulation, request: simulation.fill(request),
    ),
    CommandRoute(
        LaboratoryRoute.CENTRIFUGE,
        CentrifugeRequest,
        lambda simulation, request: simulation.operate_centrifuge(request),
    ),
    CommandRoute(
        LaboratoryRoute.MANUAL,
        ManualRequest,
        lambda simulation, request: simulation.read_manual(request),
    ),
    CommandRoute(
        LaboratoryRoute.REFRIGERATOR,
        OpeningRequest,
        lambda simulation, request: simulation.operate_refrigerator(request),
    ),
    CommandRoute(
        LaboratoryRoute.DRAWER,
        OpeningRequest,
        lambda simulation, request: simulation.operate_drawer(request),
    ),
    CommandRoute(
        LaboratoryRoute.DISPENSER,
        DispenserRequest,
        lambda simulation, request: simulation.operate_dispenser(request),
    ),
    CommandRoute(
        LaboratoryRoute.INSTRUMENT,
        InstrumentRequest,
        lambda simulation, request: simulation.move_instrument(request),
    ),
)
"""
The routes that command the running simulation.
"""


@dataclass
class LaboratoryRoutes:
    """
    Answers the laboratory's routes.
    """

    locations: DataLocations
    """
    Where the viewer keeps its scenes.
    """

    factory: SimulationFactory = field(default_factory=MujocoSimulations)
    """
    Creates contact simulations.
    """

    shelf: LaboratoryShelf = field(default_factory=LaboratoryShelf)
    """
    The shipped laboratories.
    """

    devices: DeviceShelf = field(default_factory=DeviceShelf)
    """
    The device catalog.
    """

    session: SimulationSession = field(init=False)
    """
    The contact simulation's session.
    """

    demos: Dict[LaboratoryDemo, TaskProcess] = field(init=False)
    """
    Runs each of the laboratory's robot demos.
    """

    robot_views: Dict[LaboratoryDemo, RobotLaboratoryView] = field(init=False)
    """
    The initial PR2 scene and the live view of each demo's process.
    """

    def __post_init__(self) -> None:
        self.session = SimulationSession(self.locations, self.factory)
        self.demos = {
            demo: TaskProcess.of_demo(demo, self.locations) for demo in LaboratoryDemo
        }
        self.robot_views = {
            demo: RobotLaboratoryView(process, self.shelf)
            for demo, process in self.demos.items()
        }

    @property
    def installation(self) -> LaboratoryInstallation:
        """
        Installs laboratories into the viewer's local scenes.
        """
        return LaboratoryInstallation(self.locations)

    # %% bodies

    @staticmethod
    def body(request: Request, document_class: Type[DocumentType]) -> DocumentType:
        """
        The HTTP boundary is where an unreadable body becomes an error answer, so this
        is where JSON decoding errors are caught. The body is read strictly: a command
        holding a key its document does not declare, such as a force, is refused rather
        than run without it.

        :param request: A request with a JSON body, or none for an empty object.
        :param document_class: The document the body holds.
        :return: The document.
        :raises InvalidRequestBody: When the body is not JSON.
        """
        text = request.body.decode("utf-8", errors="replace") or EMPTY_OBJECT
        try:
            data = json.loads(text)
        except ValueError as error:
            raise InvalidRequestBody(str(error)) from error
        return document_class.from_json(data, strict=True)

    # %% catalog

    def answer_laboratories(self, request: Request) -> Response:
        """
        :param request: A request for the shipped laboratories.
        :return: The laboratories and whether they are installed.
        """
        installation = self.installation
        return Response.of_json(
            LaboratoryCatalog(
                laboratories=[
                    LaboratoryEntry(
                        name=laboratory.name,
                        title=laboratory.title(),
                        installed=installation.installed(laboratory.name),
                        instruments=(
                            0
                            if laboratory.instruments() is None
                            else len(laboratory.instruments().instruments)
                        ),
                    )
                    for laboratory in self.shelf.laboratories()
                ],
                physics_available=self.factory.available(),
            )
        )

    def answer_install(self, request: Request) -> Response:
        """
        :param request: A request carrying a :class:`LaboratoryChoice`.
        :return: The bundle the laboratory is shown as.
        """
        choice = self.body(request, LaboratoryChoice)
        laboratory = self.shelf.laboratory(choice.laboratory)
        scene = self.installation.install(laboratory, laboratory.name)
        return Response.of_json(InstalledLaboratory(scene=scene))

    def answer_devices(self, request: Request) -> Response:
        """
        :param request: A request for the device catalog.
        :return: The devices.
        """
        return Response.of_json(self.devices.entries())

    def answer_preview(self, request: Request) -> Response:
        """
        :param request: A request to prepare the initial local robot laboratory.
        :return: The scene showing the compact laboratory and the PR2.
        """
        self.body(request, EmptyRequest)
        return Response.of_json(self.robot_views[LaboratoryDemo.TRANSFER].preview())

    def answer_device_file(self, request: Request, path: str) -> Response:
        """
        :param request: A request for a file of a device folder.
        :param path: ``<device>/<file>``.
        :return: The file.
        """
        name, _, relative = path.partition("/")
        folder = self.devices.folder(name)
        return Response.of_file(ConfinedDirectory(folder.directory).file(relative))

    # %% simulation

    def demo_routes(self, demo: LaboratoryDemo) -> List[RouteDeclaration]:
        """
        :param demo: One of the laboratory's robot demos.
        :return: The demo's state, start, stop and live read routes.
        """
        process = self.demos[demo]

        def answer_state(request: Request) -> Response:
            return Response.of_json(process.state())

        def answer_start(request: Request) -> Response:
            self.body(request, EmptyRequest)
            running = self.running_demo()
            if running is not None and running is not demo:
                raise DemoBusy(running)
            return Response.of_json(process.start())

        def answer_stop(request: Request) -> Response:
            self.body(request, EmptyRequest)
            return Response.of_json(process.stop())

        def answer_live_read(request: Request, path: str) -> Response:
            return self.robot_views[demo].live_read(path)

        return [
            PluginRoute(HttpMethod.GET, demo.route(DemoRoute.STATE), answer_state),
            PluginRoute(HttpMethod.POST, demo.route(DemoRoute.START), answer_start),
            PluginRoute(HttpMethod.POST, demo.route(DemoRoute.STOP), answer_stop),
            PluginPrefixRoute(
                HttpMethod.GET, demo.route(DemoRoute.LIVE), answer_live_read
            ),
        ]

    def running_demo(self) -> Optional[LaboratoryDemo]:
        """
        :return: The robot demo whose process runs, or None.
        """
        return next(
            (
                demo
                for demo, process in self.demos.items()
                if process.state().state is TaskRunState.RUNNING
            ),
            None,
        )

    def answer_state(self, request: Request) -> Response:
        """
        :param request: A request for the simulation's state.
        :return: The state.
        """
        return Response.of_json(self.session.answer())

    def answer_start(self, request: Request) -> Response:
        """
        :param request: A request carrying a :class:`LaboratoryChoice`.
        :return: The state of the started simulation.
        """
        choice = self.body(request, LaboratoryChoice)
        return Response.of_json(
            self.session.start(self.shelf.laboratory(choice.laboratory))
        )

    def answer_stop(self, request: Request) -> Response:
        """
        :param request: A request carrying an :class:`EmptyRequest`.
        :return: The state of the stopped simulation.
        """
        self.body(request, EmptyRequest)
        return Response.of_json(self.session.stop())

    def command(self, command: CommandRoute) -> Callable[[Request], Response]:
        """
        :param command: A command's route.
        :return: The handler of the route.
        """

        def handle(request: Request) -> Response:
            document = self.body(request, command.document_class)
            return Response.of_json(
                self.session.command(
                    lambda simulation: command.action(simulation, document)
                )
            )

        return handle

    def routes(self) -> List[RouteDeclaration]:
        """
        :return: Every route of the laboratory.
        """
        return [
            PluginRoute(
                HttpMethod.GET, LaboratoryRoute.LABORATORIES, self.answer_laboratories
            ),
            PluginRoute(HttpMethod.POST, LaboratoryRoute.INSTALL, self.answer_install),
            PluginRoute(HttpMethod.POST, LaboratoryRoute.PREVIEW, self.answer_preview),
            PluginRoute(HttpMethod.GET, LaboratoryRoute.DEVICES, self.answer_devices),
            PluginPrefixRoute(
                HttpMethod.GET, LaboratoryRoute.DEVICE_FILES, self.answer_device_file
            ),
            *(route for demo in LaboratoryDemo for route in self.demo_routes(demo)),
            PluginRoute(HttpMethod.GET, LaboratoryRoute.STATE, self.answer_state),
            PluginRoute(HttpMethod.POST, LaboratoryRoute.START, self.answer_start),
            PluginRoute(HttpMethod.POST, LaboratoryRoute.STOP, self.answer_stop),
            *(
                PluginRoute(HttpMethod.POST, command.route, self.command(command))
                for command in COMMAND_ROUTES
            ),
        ]


# %% plugin


@dataclass
class LaboratoryPlugin(ViewerPlugin):
    """
    Shows the shipped laboratories, their devices and their contact simulation in a side
    panel.
    """

    factory: SimulationFactory = field(default_factory=MujocoSimulations)
    """
    Creates contact simulations.
    """

    handlers: Optional[LaboratoryRoutes] = field(default=None, init=False, repr=False)
    """
    The routes and processes owned by this viewer instance.
    """

    def name(self) -> str:
        return LaboratoryName.PLUGIN.value

    def version(self) -> str:
        return version("cramera-laboratory")

    def routes(self, context: PluginContext) -> List[RouteDeclaration]:
        if self.handlers is None:
            self.handlers = LaboratoryRoutes(context.locations, self.factory)
        return self.handlers.routes()

    def web_directory(self) -> Optional[Path]:
        return WEB_DIRECTORY

    def module(self) -> Optional[str]:
        return None

    def navigation(self) -> PageEntry:
        return PageEntry(
            "Physical lab", NavigationGroup.LABORATORY, LaboratoryFile.PAGE
        )

    def close(self) -> None:
        """
        Join the contact worker and end any running robot demo.
        """
        if self.handlers is None:
            return
        handlers, self.handlers = self.handlers, None
        try:
            handlers.session.stop()
        finally:
            for process in handlers.demos.values():
                process.stop()
