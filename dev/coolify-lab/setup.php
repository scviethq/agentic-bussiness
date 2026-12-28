$password = 'Lab-'.bin2hex(random_bytes(8)).'-9x!';
$user = App\Models\User::first() ?? app(App\Actions\Fortify\CreateNewUser::class)->create(['name' => 'lab', 'email' => 'lab@example.vn', 'password' => $password, 'password_confirmation' => $password]);
$server = App\Models\Server::find(0);
$server->settings->update(['force_docker_cleanup' => false, 'docker_cleanup_threshold' => 99]);
$server->changeProxy('none', false); $server->refresh(); $server->proxy->set('force_stop', true); $server->save();
instanceSettings()->update(['is_api_enabled' => true]);
session(['currentTeam' => App\Models\Team::find(0)]);
$project = App\Models\Project::firstOrCreate(['name' => 'agentic', 'team_id' => 0]);
$token = $user->createToken('lab', ['read', 'write', 'deploy', 'delete'])->plainTextToken;
foreach (['TOKEN' => $token, 'SERVER' => $server->uuid, 'PROJECT' => $project->uuid, 'ENVIRONMENT' => $project->environments()->first()->name] as $key => $value) { echo "export COOLIFY_TEST_$key='$value'\n"; }
